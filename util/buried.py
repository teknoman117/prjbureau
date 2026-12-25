"""Designs for a macrocell that has no pin in the package: its flip-flop, as a node.

A fuzzer that finds an option of a macrocell through its pin uses these for the macrocells that
are not bonded out, where the option does not need the pin. On a device that has such macrocells
it runs them for the bonded ones as well, and requires both ways to give the same fuses and
values there (`check`), so that what is found without a pin is found the same way as with one.
"""

from . import toolchain


def needed(device, pinout):
    """Whether the device has macrocells without a pin in this package."""
    return any(macrocell['pad'] not in pinout for macrocell in device['macrocells'].values())


def run(device_name, device, package, pinout, macrocell_name, code, *, strategy={}):
    """Fit the Verilog `code`, whose flip-flop instance `dff` is placed in the macrocell as a
    node. It has the inputs CLK1, CLK2, OE1 and R (the dedicated pins) and I (the pad of another
    macrocell), and the wires Q and D."""
    macrocell_idx = list(device['macrocells']).index(macrocell_name)
    for other_macrocell_name, other_macrocell in device['macrocells'].items():
        if other_macrocell_name != macrocell_name and other_macrocell['pad'] in pinout:
            break
    else:
        assert False
    return toolchain.run(
        f"module top(input CLK1, CLK2, OE1, R, I); "
        f"wire Q, D; "
        f"{code} "
        f"endmodule",
        {
            'CLK1': pinout['C1'],
            'CLK2': pinout['C2'],
            'OE1': pinout['E1'],
            'R': pinout['R'],
            'I': pinout[other_macrocell['pad']],
            'dff': str(601 + macrocell_idx),
        },
        f"{device_name}-{package}",
        strategy=strategy)


def check(macrocell_name, option_name, with_pin, with_node):
    assert with_pin == with_node, \
           f"{option_name} of {macrocell_name}: {with_pin} with its pin, {with_node} with a node"
