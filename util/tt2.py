"""Translate a netlist of `cells.v` primitives into the TT2 format.

The fitter builds distributed with WinCUPL ship without `aprim.lib`, so they cannot read EDIF.
They do read TT2 (the Berkeley PLA files written by CUPL), so the fuzzers can be run with these
builds by translating the Yosys netlist of the fuzzer's design into TT2 instead.

The translation mirrors what the fitter does with EDIF: combinational cells are collapsed into
a sum of products for each pin and each flip-flop or latch input. A flip-flop, latch or tristate
buffer that drives a top-level output (directly or through buffers) is placed in that pin's
macrocell; any other flip-flop or latch becomes a buried node named after its instance. Any net
or instance named in `pins` (a port, or an instance of a storage or buffer cell) keeps its own
pin or node.

Yosys reads the design (`yosys_args`): the storage, tristate and buffer cells stay black boxes,
and every other cell is flattened from its definition in `cells.v` and mapped to Yosys's own
single-bit gates (`$_AND_`, `$_OR_`, `$_NOT_`, `$_XOR_`, `$_MUX_`, ...), whose functions are
fixed by Yosys. This module only collapses those gates into sums of products.
"""

import json


# Storage cells: input ports, and the TT2 suffix for each of them.
_STORAGE = {
    "DFF":     {"CLK": "C", "D": "REG"},
    "DFFE":    {"CLK": "C", "CE": "CE", "D": "REG"},
    "DFFAR":   {"CLK": "C", "AR": "AR", "D": "REG"},
    "DFFAS":   {"CLK": "C", "AS": "AP", "D": "REG"},
    "DFFARS":  {"CLK": "C", "AR": "AR", "AS": "AP", "D": "REG"},
    "DFFEARS": {"CLK": "C", "AR": "AR", "AS": "AP", "CE": "CE", "D": "REG"},
    "TFF":     {"CLK": "C", "T": "T"},
    "TFFE":    {"CLK": "C", "CE": "CE", "T": "T"},
    "TFFAR":   {"CLK": "C", "AR": "AR", "T": "T"},
    "TFFAS":   {"CLK": "C", "AS": "AP", "T": "T"},
    "TFFARS":  {"CLK": "C", "AR": "AR", "AS": "AP", "T": "T"},
    "TFFEARS": {"CLK": "C", "AR": "AR", "AS": "AP", "CE": "CE", "T": "T"},
    "LATCH":   {"EN": "LE", "AR": "AR", "AS": "AP", "CE": "CE", "D": "L"},
}

# Tristate buffers: data input, enable input, output.
_TRISTATE = {
    "TRI":   ("A", "ENA", "Q"),
    "BUFTH": ("A", "ENA", "Q"),
    "BIBUF": ("A", "EN",  "PAD"),
}

# Buffers: input, output. They are kept so that a buffer can be named in `pins`, and so that a
# flip-flop reaches a pin only through a chain of buffers that nothing else reads.
_BUFFERS = {
    "BUF":    ("A", "Q"),
    "OUTBUF": ("A", "Q"),
}

# The cells Yosys keeps as black boxes: the above, and the ones not supported (an error below).
BOXES = [*_STORAGE, *_TRISTATE, *_BUFFERS, "JKFFEARS"]


def yosys_args(cells, design, netlist):
    """Yosys arguments that read `cells` (`cells.v`) and the Verilog file `design`, and write the
    JSON netlist `netlist` that `translate` reads."""
    return [
        # `cells.v` is read in full, for the definitions of the gates; reading BUFTH, TRI and BIBUF
        # warns about tri-state logic, which never reaches the netlist (they are boxed)
        "-p", "logger -nowarn \"limited support for tri-state logic\"",
        # -noblackbox: the empty definitions (LATCH, JKFFEARS) are boxed by name, like the others
        "-p", f"read_verilog -noblackbox {cells}",
        "-p", f"read_verilog {design}",
        "-p", f"blackbox {' '.join(BOXES)}",
        "-p", "hierarchy -auto-top",
        "-p", "flatten -noscopeinfo",
        # the gates' expressions to single-bit gates; nothing is optimised away, so that every
        # reader of a net stays (see `through_buffers`)
        "-p", "techmap",
        "-p", f"write_json {netlist}",
    ]


# Yosys's single-bit gates (the `simcells` library): input ports, and the function.
_GATES = {
    "$_BUF_":    (("A",),          lambda a: a),
    "$_NOT_":    (("A",),          lambda a: ~a),
    "$_AND_":    (("A", "B"),      lambda a, b: a & b),
    "$_NAND_":   (("A", "B"),      lambda a, b: ~(a & b)),
    "$_OR_":     (("A", "B"),      lambda a, b: a | b),
    "$_NOR_":    (("A", "B"),      lambda a, b: ~(a | b)),
    "$_XOR_":    (("A", "B"),      lambda a, b: a ^ b),
    "$_XNOR_":   (("A", "B"),      lambda a, b: ~(a ^ b)),
    "$_ANDNOT_": (("A", "B"),      lambda a, b: a & ~b),
    "$_ORNOT_":  (("A", "B"),      lambda a, b: a | ~b),
    "$_MUX_":    (("A", "B", "S"), lambda a, b, s: (s & b) | (~s & a)),
    "$_NMUX_":   (("A", "B", "S"), lambda a, b, s: ~((s & b) | (~s & a))),
}


class Sop:
    """A sum of products over named literals; a product is a frozenset of (name, polarity)."""

    def __init__(self, products):
        products = {p for p in products if not any((n, not v) in p for n, v in p)}
        self.products = frozenset(p for p in products if not any(q < p for q in products))

    @classmethod
    def zero(cls):
        return cls([])

    @classmethod
    def one(cls):
        return cls([frozenset()])

    @classmethod
    def literal(cls, name):
        return cls([frozenset([(name, True)])])

    def is_zero(self):
        return not self.products

    def is_one(self):
        return frozenset() in self.products

    def __or__(self, other):
        return Sop(self.products | other.products)

    def __and__(self, other):
        return Sop(p | q for p in self.products for q in other.products)

    def __invert__(self):
        result = Sop.one()
        for p in self.products:
            result &= Sop([frozenset([(n, not v)]) for n, v in p])
        return result

    def __xor__(self, other):
        return (self & ~other) | (~self & other)


class _Netlist:
    def __init__(self, module, pins):
        self.module = module
        self.pins = pins
        self.driver = {}                    # bit -> (cell name, port) or ("$port", port name)
        self.cells = module["cells"]
        for name, port in module["ports"].items():
            if port["direction"] in ("input", "inout"):
                for bit in port["bits"]:
                    self.driver.setdefault(bit, ("$port", name))
        for name, cell in self.cells.items():
            for port, bits in cell["connections"].items():
                if cell["port_directions"].get(port) == "output":
                    for bit in bits:
                        self.driver[bit] = (name, port)
        self.readers = {}
        for name, cell in self.cells.items():
            for port, bits in cell["connections"].items():
                if cell["port_directions"].get(port) == "input":
                    for bit in bits:
                        self.readers.setdefault(bit, []).append((name, port))

    def bit(self, cell, port):
        bits = self.cells[cell]["connections"].get(port)
        if not bits:
            return None
        assert len(bits) == 1, f"{cell}.{port} is not a single bit"
        return bits[0]


def translate(netlist, pins):
    """Translate a Yosys JSON netlist (a dict, written as `yosys_args` says) of a single top
    module into TT2 text. `pins` maps port and instance names to pin or node numbers."""
    (module,) = [m for m in netlist["modules"].values()
                 if not m.get("attributes", {}).get("blackbox")]
    n = _Netlist(module, pins)
    for name in pins:
        if name not in module["ports"] and name not in n.cells:
            raise ValueError(f"`pins` names {name}, which is not a port or an instance of a "
                             f"storage, tristate or buffer cell")

    outputs = [name for name, port in module["ports"].items()
               if port["direction"] in ("output", "inout")]
    port_of_bit = {}
    for name in outputs:
        (bit,) = module["ports"][name]["bits"]
        port_of_bit[bit] = name

    def through_buffers(bit):
        # Follow `bit` forward through single-reader buffers to a top-level output.
        seen = set()
        while bit not in port_of_bit and bit not in seen:
            seen.add(bit)
            readers = n.readers.get(bit, [])
            if len(readers) != 1:
                return None
            cell, port = readers[0]
            kind = n.cells[cell]["type"]
            if kind in _BUFFERS and cell not in pins:
                bit = n.bit(cell, _BUFFERS[kind][1])
            elif kind in _TRISTATE and port == _TRISTATE[kind][0]:
                bit = n.bit(cell, _TRISTATE[kind][2])
            else:
                return None
        return port_of_bit.get(bit)

    # Name every signal that becomes a pin or a node.
    signal_of = {}                          # cell name -> TT2 signal name
    nodes = []
    for name, cell in n.cells.items():
        kind = cell["type"]
        if kind in _STORAGE:
            port = through_buffers(n.bit(name, "Q"))
            if port is not None and name not in pins:
                signal_of[name] = port
            else:
                signal_of[name] = name
                nodes.append(name)
        elif kind in _TRISTATE:
            port = through_buffers(n.bit(name, _TRISTATE[kind][2]))
            assert port is not None, f"tristate buffer {name} does not drive a pin"
            signal_of[name] = port
        elif kind in _BUFFERS:
            if name in pins:
                signal_of[name] = name
                nodes.append(name)
        elif kind not in _GATES:
            raise ValueError(f"cell {name} has unsupported type {kind}")

    pin_of_signal = {**{name: name for name in outputs}}
    storage_pins = {signal_of[name] for name, cell in n.cells.items()
                    if cell["type"] in _STORAGE and signal_of[name] in pin_of_signal}

    # Sums of products for nets, over TT2 input labels.
    memo = {}

    def net(bit):
        if bit in ("0", "x", "z"):
            return Sop.zero()
        if bit == "1":
            return Sop.one()
        if bit in memo:
            return memo[bit]
        if bit not in n.driver:
            raise ValueError(f"net {bit} has no driver")
        cell, port = n.driver[bit]
        if cell == "$port":
            label = f"{port}.PIN" if port in outputs and \
                module["ports"][port]["direction"] == "inout" else port
            result = Sop.literal(label)
        else:
            kind = n.cells[cell]["type"]
            if kind in _STORAGE:
                result = Sop.literal(f"{signal_of[cell]}.Q")
            elif kind in _TRISTATE:
                # the net driven by a tristate buffer (or the output of BIBUF) is the pad
                result = Sop.literal(f"{signal_of[cell]}.PIN")
            elif cell in signal_of:
                result = Sop.literal(signal_of[cell])
            else:
                result = gate_function(cell)
        memo[bit] = result
        return result

    def gate_function(cell):
        kind = n.cells[cell]["type"]
        if kind in _BUFFERS:
            return net(n.bit(cell, _BUFFERS[kind][0]))
        ins, fn = _GATES[kind]
        return fn(*[net(n.bit(cell, p)) for p in ins])

    functions = []                          # (output label, Sop)
    for name in outputs:
        (bit,) = module["ports"][name]["bits"]
        if bit in ("0", "1", "x", "z"):
            functions.append((name, net(bit)))
            continue
        driver = n.driver.get(bit)
        if driver is None or driver == ("$port", name):
            continue
        if any(signal_of.get(c) == name for c, cell in n.cells.items()
               if cell["type"] in _STORAGE or cell["type"] in _TRISTATE):
            continue
        functions.append((name, net(bit)))
    for name, cell in n.cells.items():
        kind = cell["type"]
        if kind in _STORAGE:
            signal = signal_of[name]
            for port, suffix in _STORAGE[kind].items():
                bit = n.bit(name, port)
                if bit is None:
                    continue
                f = net(bit)
                if suffix == "LE":
                    # The enable of the EDIF `LATCH` primitive has the opposite polarity to the
                    # TT2 `.LE` function: with `.LE = EN` the fitter inverts the global clock
                    # that it does not invert for `LATCH` in EDIF (see `003-ff_type`).
                    f = ~f
                if suffix == "CE" and f.is_one():
                    continue
                if suffix in ("AR", "AP") and f.is_zero():
                    continue
                functions.append((f"{signal}.{suffix}", f))
        elif kind in _TRISTATE:
            data, enable, _ = _TRISTATE[kind]
            signal = signal_of[name]
            if signal not in storage_pins:
                functions.append((signal, net(n.bit(name, data))))
            functions.append((f"{signal}.OE", net(n.bit(name, enable))))
        elif name in signal_of:
            functions.append((signal_of[name], gate_function(name)))

    inputs = sorted({lit for _, f in functions for p in f.products for lit, _ in p})
    rows = []
    for index, (label, f) in enumerate(functions):
        # Note that the fitter does not allocate the cubes of a sum to product terms in this order;
        # fuzzers that compare designs with different sums limit the comparison to the
        # macrocell configuration fuses.
        for p in sorted(f.products, key=lambda p: sorted(p)):
            literals = dict(p)
            row = "".join("-" if lit not in literals else "1" if literals[lit] else "0"
                          for lit in inputs)
            rows.append((row, index))

    def decl(name):
        return f"{name}+:{pins[name]}" if name in pins else f"{name}+"

    pin_names = [name for name, port in module["ports"].items()]
    lines = [f"#$ PINS {len(pin_names)} {' '.join(decl(name) for name in pin_names)}"]
    if nodes:
        lines.append(f"#$ NODES {len(nodes)} {' '.join(decl(name) for name in nodes)}")
    lines += [
        f".i {len(inputs)}",
        f".o {len(functions)}",
        ".type f",
        *([f".ilb {' '.join(inputs)}"] if inputs else []),    # CUPL omits it without inputs
        f".ob {' '.join(label for label, _ in functions)}",
        f".phase {'1' * len(functions)}",
        f".p {len(rows)}",
    ]
    for row, index in rows:
        outs = "".join("1" if i == index else "0" for i in range(len(functions)))
        lines.append(f"{row} {outs}")
    lines.append(".e")
    return "\n".join(lines) + "\n"


def translate_file(json_path, pins):
    with open(json_path) as f:
        return translate(json.load(f), pins)
