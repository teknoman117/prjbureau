import argparse
import textwrap

from .svf import SVFParser, SVFEventHandler
from .device import ATF15xxInstr


class SVFRecorder(SVFEventHandler):
    """Records what an AS-series programming SVF does: the steps in order, and their effect."""

    # the AS series' data instructions (ATF_DATA0..3)
    DATA_INSTRUCTIONS = range(ATF15xxInstr.ISC_DATA, ATF15xxInstr.ISC_DATA + 4)

    def __init__(self, *, address_msb_first=False, data_instructions=None, erase_instruction=None):
        self.address_msb_first = address_msb_first
        self.erase_instruction = erase_instruction or ATF15xxInstr.ISC_LATCH_ERASE
        self.data_instructions = set(data_instructions or self.DATA_INSTRUCTIONS)
        self.steps = []         # short descriptions, in order
        self.addresses = {}     # data instruction -> addresses scanned before it, in order
        self.idcode = None      # expected IDCODE (a 32-bit scan with TDO), if any
        self.erases = 0
        self.programmed = {}    # address -> word: the AND of every write (programming clears)
        self.program_order = [] # address of every write, in order
        self.verified = {}      # address -> expected word
        self._ir = None
        self._addr = None
        self._data = None

    def _ignore(self, *args, **kwargs):
        pass
    svf_frequency = svf_endir = svf_enddr = svf_hir = svf_tir = svf_hdr = svf_tdr = _ignore
    svf_piomap = svf_pio = _ignore

    def svf_trst(self, mode):
        self.steps.append("TRST {}".format(mode))

    def svf_state(self, state, path):
        self.steps.append("STATE {}".format(state))

    def svf_sir(self, tdi, smask, tdo, mask):
        self._ir = int.from_bytes(tdi.tobytes(), 'little')
        self.steps.append("IR {:03x}".format(self._ir))
        if self._ir == self.erase_instruction:
            self.erases += 1

    def svf_sdr(self, tdi, smask, tdo, mask):
        # (the data of short scans: keys, the small registers; addresses are listed separately)
        if self._ir == ATF15xxInstr.ISC_ADDRESS:
            value = " (address)"
        elif len(tdi) <= 32:
            value = " ({:x})".format(int.from_bytes(tdi.tobytes(), 'little'))
        else:
            value = ""
        self.steps.append("DR {}{}{}".format(len(tdi), value, " expect" if tdo is not None else ""))
        if self._ir in self.data_instructions and self._addr is not None:
            self.addresses.setdefault(self._ir, []).append(self._addr)
        if self._ir == ATF15xxInstr.IDCODE and tdo is not None and len(tdo) == 32:
            self.idcode = int.from_bytes(tdo.tobytes(), 'little')
        elif self._ir == ATF15xxInstr.ISC_ADDRESS:
            self._addr = int(tdi.to01(), 2) if self.address_msb_first \
                else int.from_bytes(tdi.tobytes(), 'little')
        elif self._ir is not None and (self._ir & ~0x3) == ATF15xxInstr.ISC_DATA:
            if tdo is not None:
                self.verified[self._addr] = tdo.to01()
            else:
                self._data = tdi.to01()

    def svf_runtest(self, run_state, run_count, run_clock, min_time, max_time, end_state):
        wait = "{} s".format(min_time) if min_time is not None else "{} {}".format(run_count, run_clock)
        self.steps.append("WAIT {}".format(wait))
        if self._ir == ATF15xxInstr.ISC_PROGRAM_ERASE and self._addr is not None \
                and self._data is not None:
            old = self.programmed.get(self._addr)
            self.programmed[self._addr] = self._data if old is None else \
                "".join(min(a, b) for a, b in zip(old, self._data))
            self.program_order.append(self._addr)
            self._data = None


def ranges(values):
    """'a..b c d..e' for the distinct values, in hexadecimal."""
    out, start, prev = [], None, None
    for v in sorted(set(values)) + [None]:
        if start is not None and v is not None and v == prev + 1:
            prev = v
            continue
        if start is not None:
            out.append("{:x}".format(start) if start == prev else "{:x}..{:x}".format(start, prev))
        start = prev = v
    return " ".join(out)


def record(file, **kwargs):
    recorder = SVFRecorder(**kwargs)
    SVFParser(file.read(), recorder).parse_file()
    return recorder


def collapsed(steps):
    """The steps with runs of the same step counted, and the per-word blocks of programming and
    verification shown once with their count."""
    out = []
    for step in steps:
        if out and out[-1][0] == step:
            out[-1][1] += 1
        else:
            out.append([step, 1])
    # fold repeated blocks (e.g. address/data/program/wait per word) of up to 12 steps
    i, folded = 0, []
    while i < len(out):
        for size in range(1, 13):
            block = out[i:i + size]
            n = 1
            while out[i + n * size:i + (n + 1) * size] == block:
                n += 1
            if n > 2:
                folded.append(("[ " + " | ".join(s if c == 1 else "{} x{}".format(s, c)
                                                  for s, c in block) + " ]", n))
                i += n * size
                break
        else:
            folded.append(tuple(out[i]))
            i += 1
    return ["{}{}".format(s, " x{}".format(c) if c > 1 else "") for s, c in folded]


def describe(recorder):
    lines = ["IDCODE expected: {}".format("{:08x}".format(recorder.idcode)
                                         if recorder.idcode is not None else "none"),
             "erases: {}".format(recorder.erases),
             "words programmed: {}, verified: {}".format(len(recorder.programmed),
                                                          len(recorder.verified)),
             "last writes: {}".format(" ".join("{:03x}".format(a)
                                               for a in recorder.program_order[-4:])),
             "addresses scanned before each data instruction:"]
    lines += ["  IR {:03x}: {}".format(ir, ranges(addrs)) for ir, addrs in sorted(recorder.addresses.items())]
    lines += ["steps:"]
    lines += ["  " + s for s in collapsed(recorder.steps)]
    return "\n".join(lines)


def compare(a, b):
    """The differences in effect between two recordings, as lines (empty: none)."""
    out = []
    for what in ('idcode', 'erases'):
        if getattr(a, what) != getattr(b, what):
            out.append("{}: {} / {}".format(what, getattr(a, what), getattr(b, what)))
    for what in ('programmed', 'verified'):
        x, y = getattr(a, what), getattr(b, what)
        for addr in sorted(set(x) | set(y)):
            if x.get(addr) != y.get(addr):
                out.append("{} {:03x}: {} / {}".format(what, addr, x.get(addr), y.get(addr)))
    return out


def arg_parser():
    parser = argparse.ArgumentParser(description=textwrap.dedent("""
    Show what an AS-series programming SVF file does: the IDCODE it expects, its erases, the
    final value of every word it programs (the AND of every write to it, as programming only
    clears cells), the expected value of every word it verifies, and its steps (instructions,
    data lengths, waits), with repeated per-word blocks folded. With two files, compare their
    effect instead (the order of the steps is not compared). Works on the SVF files written by
    the vendor's programming software as on those written by fuseconv.
    """))
    parser.add_argument(
        '-d', '--device', metavar='DEVICE', default=None,
        help='read the files as for DEVICE; for a BE-series device, the BE protocol: 16-bit '
             'addresses MSB first, page and word data, bulk erase, and the words programmed as '
             'fuseconv reads them back (verified words are not listed)')
    parser.add_argument('svf', metavar='SVF', type=argparse.FileType('r'), nargs='+',
                        help='one file to describe, or two to compare')
    return parser


def record_as(file, device_name):
    """`record`, for the named device (AS by default; the BE series by its own protocol)."""
    from .fuseconv import DEVICES, read_svf
    from .device_be import ATF15xxBEDevice, ATF15xxBEInstr
    device = DEVICES[device_name] if device_name else None
    if device is None or not issubclass(device, ATF15xxBEDevice):
        return record(file)
    text = file.read()
    import io
    recorder = record(io.StringIO(text), address_msb_first=True,
                      data_instructions=(ATF15xxBEInstr.ISC_PAGE_DATA, ATF15xxBEInstr.ISC_WORD_DATA),
                      erase_instruction=ATF15xxBEInstr.ISC_BULK_ERASE)
    words, _ = read_svf(io.StringIO(text), device)
    recorder.programmed = {index: word.to01() for index, word in words.items()}
    recorder.verified = {}
    return recorder


def main():
    args = arg_parser().parse_args()
    if len(args.svf) == 1:
        print(describe(record_as(args.svf[0], args.device)))
    elif len(args.svf) == 2:
        diffs = compare(record_as(args.svf[0], args.device), record_as(args.svf[1], args.device))
        print("\n".join(diffs) if diffs else "same effect")
        raise SystemExit(1 if diffs else 0)
    else:
        raise SystemExit("one or two SVF files")


if __name__ == '__main__':
    main()
