import argparse
import textwrap
from bitarray import bitarray

from .jesd3 import JESD3Parser
from .svf import SVFParser, SVFEventHandler
from .device import *


def read_jed(file, *, with_security=False):
    """The fuse array and the design specification; with `with_security`, also the security
    field (`G`: 1 asks the programmer to set read protection, 0 or absent does not)."""
    parser = JESD3Parser(file.read().encode('ascii'))
    parser.parse()
    if with_security:
        return parser.fuse, parser.design_spec.decode('ascii'), bool(parser.security_fuse)
    return parser.fuse, parser.design_spec.decode('ascii')


def write_jed(file, jed_bits, *, comment):
    assert '*' not in comment
    file.write("\x02{}*\n".format(comment))
    file.write("QF{}* F0*\n".format(len(jed_bits)))
    chunk_size = 64
    for start in range(0, len(jed_bits), chunk_size):
        file.write("L{:05d} {}*\n".format(start, jed_bits[start:start+chunk_size].to01()))
    file.write("\x030000\n")


class ATFSVFEventHandler(SVFEventHandler):
    def ignored(self, *args, **kwargs):
        pass
    svf_frequency = ignored
    svf_trst = ignored
    svf_state = ignored
    svf_endir = ignored
    svf_enddr = ignored
    svf_hir = ignored
    svf_sir = ignored
    svf_tir = ignored
    svf_hdr = ignored
    svf_sdr = ignored
    svf_tdr = ignored
    svf_runtest = ignored
    svf_piomap = ignored
    svf_pio = ignored

    def __init__(self):
        self.ir = None
        self.erase = False
        self.addr = 0
        self.data = b''
        self.bits = {}

    def svf_sir(self, tdi, smask, tdo, mask):
        self.ir = int.from_bytes(tdi.tobytes(), 'little')
        if self.ir == ATF15xxInstr.ISC_LATCH_ERASE:
            self.erase = True
        if self.ir == ATF15xxInstr.ISC_DATA:
            self.erase = False

    def svf_sdr(self, tdi, smask, tdo, mask):
        if self.ir == ATF15xxInstr.ISC_ADDRESS:
            self.addr = int.from_bytes(tdi.tobytes(), 'little')
        if (self.ir & ~0x3) == ATF15xxInstr.ISC_DATA:
            self.data = tdi

    def svf_runtest(self, run_state, run_count, run_clock, min_time, max_time, end_state):
        if not self.erase and self.ir == ATF15xxInstr.ISC_PROGRAM_ERASE:
            # Programming only clears cells, so a word written twice holds the AND of both
            # (the protection word is written again at the end of a flow).
            if self.addr in self.bits:
                self.bits[self.addr] = self.bits[self.addr] & self.data
            else:
                self.bits[self.addr] = self.data


def read_svf(file):
    handler = ATFSVFEventHandler()
    parser = SVFParser(file.read(), handler)
    parser.parse_file()
    return handler.bits, ''


def _bitarray_to_hex(input_bits):
    bits = bitarray(input_bits, endian="little")
    bits.bytereverse()
    bits.reverse()
    return bits.tobytes().hex()


OPERATIONS = ('program', 'verify', 'erase', 'blank-check')
# Operations that only the vendor software has (`--flow vendor`).
VENDOR_OPERATIONS = OPERATIONS + ('secure', 'verify-secure', 'read-ues', 'read', 'identify')
FLOWS = ('safe', 'vendor')


def protection_word(device):
    """The address of the word holding `read_protection` and `jtag_pin_func`, and those two cells."""
    addr, rp_col = device.jed_to_svf_coords(device.read_protection_fuse)
    addr2, jtag_col = device.jed_to_svf_coords(device.jtag_pin_func_fuse)
    assert addr == addr2
    return addr, rp_col, jtag_col


def blank_words(device):
    """Every word of the device as an erased device holds it: all ones."""
    ones = bitarray(device.fuse_count)
    ones.setall(1)
    return device.jed_to_svf(ones)


class VendorSVF:
    """An SVF file laid out as the vendor programming software (Atmel ATMISP 7.3) lays its files
    out: revision D, CR LF line ends, `STATE` lines for every move, waits as `RUNTEST n E-6 SEC`,
    scans as hex without padding beyond the last digit. The first line names the writer; apart
    from it (and from the line with the date that the vendor's files have second, which this
    one has not) a file written for one of the vendor's operations is the vendor's, byte for
    byte (util/test_fuseconv_vendor.py)."""

    def __init__(self, file):
        self.file = file
        if hasattr(file, 'reconfigure'):
            file.reconfigure(newline='')  # the line ends are written as they are
        self.line("//  SVF file written by prjbureau fuseconv")
        self.line("//  SVF Rev. D  ")
        for statement in ("TRST ABSENT", "ENDIR IDLE", "ENDDR IDLE", "HDR 0", "HIR 0", "TDR 0",
                          "TIR 0"):
            self.line(statement + ";")

    def line(self, text):
        self.file.write(text + "\r\n")

    @staticmethod
    def hex(length, value):
        return "{:0{}x}".format(value, (length + 3) // 4)

    def sir(self, length, value):
        self.line("SIR {} TDI ({});".format(length, self.hex(length, value)))

    def sdr(self, length, tdi, tdo=None, mask=None):
        text = "SDR {} TDI ({})".format(length, self.hex(length, tdi))
        if tdo is None:
            return self.line(text + ";")
        self.line(text)
        if mask is None:
            return self.line("\tTDO ({});".format(self.hex(length, tdo)))
        self.line("\tTDO ({})".format(self.hex(length, tdo)))
        self.line("\tMASK ({});".format(self.hex(length, mask)))

    def state(self, name):
        self.line("STATE {};".format(name))

    def wait(self, microseconds):
        self.line("RUNTEST {}E-6 SEC;".format(microseconds))


def run_flow(out, device, operation, svf_bits, *, security=False):
    """Perform `operation` of the database's flow (`jtag.flow.operations`, docs/schema.rst
    "Programming") on `out`, which takes scans, state moves and waits (`VendorSVF`).
    `svf_bits` are the words of the fuse map (not needed by every operation); `security` is
    its security field."""
    jtag, flow = device.jtag, device.jtag['flow']
    blank = blank_words(device)
    value = lambda word: sum(bit << index for index, bit in enumerate(word))

    def run(steps, address=None, word=None):
        for step in steps:
            kind = step[0]
            if kind == 'ir':
                out.sir(jtag['ir_length'], jtag['instructions'][step[1]])
            elif kind == 'ir_data':
                out.sir(jtag['ir_length'], device.data_instruction(address))
            elif kind == 'dr_key':
                out.sdr(jtag['key_length'], jtag[step[1] + '_key'])
            elif kind == 'dr_idcode':
                if not device.idcode_known:
                    # only the bit that every IDCODE has
                    out.sdr(1, 1, 1, 1)
                else:
                    mask = 0xffffffff if step[1] == 'exact' else device.idcode_mask
                    out.sdr(32, 0xffffffff, device.idcode & device.idcode_mask, mask)
            elif kind == 'dr_address':
                out.sdr(jtag['address_length'], address)
            elif kind == 'dr_word':
                out.sdr(len(word), value(word))
            elif kind == 'dr_word_expect':
                mask = (1 << len(word)) - 1 if step[1] == 'mask' else None
                out.sdr(len(word), value(word), value(word), mask)
            elif kind == 'dr_status':
                out.sdr(flow['status_length'], 0)
            elif kind == 'idle':
                out.state('IDLE')
            elif kind == 'reset':
                out.state('RESET')
            elif kind == 'wait':
                out.wait(flow['waits'][step[1]])
            elif kind == 'call':
                run(flow['procedures'][step[1]], address, word)
            elif kind == 'each_word':
                words = svf_bits if step[1] == 'fuses' else blank
                for first, last in flow['order']:
                    for each in range(first, last):
                        run(step[2], each, words[each])
                    run(step[3])
            elif kind == 'word':
                if step[2] == 'fuses':
                    data = svf_bits[step[1]]
                elif step[2] == 'blank':
                    data = blank[step[1]]
                else:
                    data = bitarray([(step[2] >> index) & 1
                                     for index in range(device.word_size(step[1]))])
                run(step[3], step[1], data)
            elif kind == 'if_security':
                if security:
                    run(step[1], address, word)
            else:
                assert False, step

    run(flow['operations'][operation])


def write_svf(file, svf_bits, device, *, comment, operation='program', secure=False,
              flow='safe', security=False):
    """Write an SVF file that performs `operation` on a single device.

    program      erase, program every word, verify it, as the vendor's software does; in the
                 order docs/options/program.rst requires: the word with `arming_switch` after
                 every other, then the word with `read_protection` and `jtag_pin_func`, written
                 first with both off (1) so that everything can be verified, and once more at
                 the very end with its final value if the fuse map or `secure` asks for read
                 protection or user pins
    verify       compare every word with `svf_bits`
    erase        erase, then check that every word is blank
    blank-check  check that every word is blank

    `secure` sets read protection after programming and verifying (the vendor's
    Program/Verify/Secure, and its Program/Verify of a JED file with `G1`).

    With `flow` "vendor" the file is the one the vendor programming software writes for the
    operation (the database's `jtag.flow`, in the vendor's layout): the words in the vendor's
    order, with its waits and its moves between them. There `security` is the fuse map's
    security field, `secure` asks for the vendor's Program/Verify/Secure, and the other
    operations of the database exist too (VENDOR_OPERATIONS).
    """
    if flow == 'vendor':
        assert operation in VENDOR_OPERATIONS
        name = operation.replace('-', '_')
        if name == 'program' and secure:
            name = 'program_secure'
        run_flow(VendorSVF(file), device, name, svf_bits, security=security)
        return
    secure = secure or security
    jtag, waits = device.jtag, device.jtag['flow']['waits']
    # This code is kind of awful.
    def emit_header():
        for comment_line in comment.splitlines():
            file.write("// {}\n".format(comment_line))
        file.write("TRST ABSENT;\n")
        file.write("ENDIR IDLE;\n")
        file.write("ENDDR IDLE;\n")
        file.write("HDR 0;\n")
        file.write("HIR 0;\n")
        file.write("TDR 0;\n")
        file.write("TIR 0;\n")
        file.write("STATE RESET;\n")
    def emit_ir(instruction):
        file.write("SIR {} TDI ({:03x});\n".format(jtag['ir_length'], instruction))
    def emit_key(key):
        file.write("SDR {} TDI ({:03x});\n".format(jtag['key_length'], key))
    def emit_address(address):
        file.write("SDR {} TDI ({:03x});\n".format(jtag['address_length'], address))
    def emit_wait(name):
        file.write("RUNTEST IDLE {}E-6 SEC;\n".format(waits[name]))
    def emit_check_idcode(idcode, mask=0xffffffff):
        file.write("// Check IDCODE\n")
        emit_ir(ATF15xxInstr.IDCODE)
        file.write("SDR 32 TDI (ffffffff)\n\tTDO ({:08x})\n\tMASK ({:08x});\n".format(idcode, mask))
    def emit_enable():
        file.write("// ISC enable\n")
        emit_ir(ATF15xxInstr.ISC_CONFIG)
        emit_key(jtag['enable_key'])
        file.write("STATE IDLE;\n")
    def emit_disable():
        file.write("// ISC disable\n")
        emit_ir(ATF15xxInstr.ISC_CONFIG)
        emit_key(jtag['disable_key'])
        file.write("STATE IDLE;\n")
    def emit_unknown():
        # ATMISP does this for unknown reasons. DR seems to be just BYPASS. Removing this
        # doesn't do anything (and shouldn't do anything, since ATMISP doesn't go through RTI
        # or capture/update DR), but let's keep it for now. Vendor tools wouldn't emit SIR
        # without any reason whatsoever, right? Right??
        file.write("// ISC unknown\n")
        emit_ir(ATF15xxInstr.ISC_UNKNOWN)
    def emit_erase():
        file.write("// ISC erase\n")
        emit_ir(ATF15xxInstr.ISC_LATCH_ERASE)
        emit_ir(ATF15xxInstr.ISC_PROGRAM_ERASE)
        emit_wait('erase')
        emit_unknown()
    def emit_program(address, data):
        file.write("// ISC program word\n")
        emit_ir(ATF15xxInstr.ISC_ADDRESS)
        emit_address(address)
        emit_ir(device.data_instruction(address))
        file.write("SDR {} TDI ({:0{}x});\n".format(len(data),
            int(data.to01()[::-1], 2), len(data) // 4))
        emit_ir(ATF15xxInstr.ISC_PROGRAM_ERASE)
        emit_wait('program')
        emit_unknown()
    def emit_verify(address, data):
        file.write("// ISC verify word\n")
        emit_ir(ATF15xxInstr.ISC_ADDRESS)
        emit_address(address)
        emit_ir(ATF15xxInstr.ISC_READ)
        emit_wait('read')
        emit_ir(device.data_instruction(address))
        file.write("SDR {} TDI ({:0{}x})\n\tTDO ({:0{}x})\n\tMASK ({:0{}x});\n".format(len(data),
            int(data.to01()[::-1], 2), len(data) // 4,
            int(data.to01()[::-1], 2), len(data) // 4,
            (1 << len(data)) - 1, len(data) // 4))

    assert operation in OPERATIONS
    emit_header()
    emit_check_idcode(device.idcode, getattr(device, 'idcode_mask', 0xffffffff))
    emit_enable()
    if operation in ('erase', 'blank-check'):
        if operation == 'erase':
            emit_erase()
        for svf_row, word in sorted(blank_words(device).items()):
            emit_verify(svf_row, word)
    elif operation == 'verify':
        for svf_row in svf_bits:
            emit_verify(svf_row, svf_bits[svf_row])
    else:
        # The protection word last, and first with both options off so that the words before
        # it, and itself, can be verified (docs/options/program.rst).
        prot, rp_col, jtag_col = protection_word(device)
        final = svf_bits[prot].copy()
        if secure:
            final[rp_col] = 0
        safe = final.copy()
        safe[rp_col] = 1
        safe[jtag_col] = 1
        config = device.jed_to_svf_coords(device.arming_switch_fuse)[0]
        order = [r for r in svf_bits if r not in (prot, config)] + [config]
        emit_erase()
        for svf_row in order:
            emit_program(svf_row, svf_bits[svf_row])
        emit_program(prot, safe)
        for svf_row in order:
            emit_verify(svf_row, svf_bits[svf_row])
        emit_verify(prot, safe)
        if final != safe:
            file.write("// Protection word, final value (cannot be verified once it applies)\n")
            emit_program(prot, final)
    emit_disable()


class ATFFileType(argparse.FileType):
    def __call__(self, value):
        file = super().__call__(value)
        filename = file.name.lower()
        if not (filename.endswith('.jed') or filename.endswith('.svf')):
            raise argparse.ArgumentTypeError('{} is not a JED or SVF file'.format(filename))
        return file


def arg_parser():
    parser = argparse.ArgumentParser(description=textwrap.dedent("""
    Convert between ATF15xx JED and SVF files. The type of the file is determined by the extension
    (``.jed`` or ``.svf``, respectively).

    If an SVF file is provided as an input, it is used to drive the JTAG programming state machine
    of a simulated device. The state machine is greatly simplified and only functions correctly
    when driven with vectors that program every non-reserved bit at least once.
    """))
    parser.add_argument(
        '-d', '--device', metavar='DEVICE',
        choices=tuple(AS_DEVICES), default='ATF1502AS',
        help='Select the device to use.')
    parser.add_argument(
        '--flow', choices=FLOWS, default='safe',
        help='How the SVF file goes about the operation: safe (the default) programs the words '
             'in the order the programming options require and applies the IDCODE mask; vendor '
             'writes the file that the vendor programming software writes for the operation, '
             'from the steps in the chip database (its order of the words, its waits, every bit '
             'of the IDCODE compared, its layout).')
    parser.add_argument(
        '--operation', choices=VENDOR_OPERATIONS, default='program',
        help='The SVF file performs: program (erase, program, verify; the default), verify, '
             'erase (and check that the device is blank), or blank-check. Only program and '
             'verify take an input file. With --flow vendor also: secure (set read protection), '
             'verify-secure, read-ues, read (the vendor\'s Load) and identify (its Bypass: the '
             'IDCODE check alone).')
    parser.add_argument(
        '--secure', action='store_true',
        help='Set read protection after programming (also done when the JED file has G1). '
             'With --flow vendor: the vendor\'s Program/Verify/Secure.')
    parser.add_argument(
        'input', metavar='INPUT', type=ATFFileType('r'), nargs='?',
        help='Read fuses from file INPUT (with --operation program or verify).')
    parser.add_argument(
        'output', metavar='OUTPUT', type=ATFFileType('w'),
        help='Write fuses to file OUTPUT.')
    return parser


def main(argv=None):
    args = arg_parser().parse_args(argv)
    try:
        convert(args)
    finally:
        for file in (args.input, args.output):
            if file is not None:
                file.close()


def convert(args):
    device = AS_DEVICES[args.device]

    if args.operation not in OPERATIONS and args.flow != 'vendor':
        raise SystemExit(f"--operation {args.operation} needs --flow vendor")
    if args.operation not in ('program', 'verify'):
        if args.input is not None:
            raise SystemExit(f"--operation {args.operation} takes no input file")
        if not args.output.name.lower().endswith('.svf'):
            raise SystemExit(f"--operation {args.operation} writes an SVF file")
        write_svf(args.output, {}, device, comment=args.device, operation=args.operation,
                  flow=args.flow)
        return
    if args.input is None:
        raise SystemExit("an input file is required")

    jed_bits = svf_bits = None
    security = False
    if args.input.name.lower().endswith('.jed'):
        jed_bits, comment, security = read_jed(args.input, with_security=True)
        if device.fuse_count != len(jed_bits):
            raise SystemExit(f"Device has {device.fuse_count} fuses, JED file "
                             f"has {len(jed_bits)}; wrong --device option?")
    elif args.input.name.lower().endswith('.svf'):
        svf_bits, comment = read_svf(args.input)
    else:
        assert False

    if args.output.name.lower().endswith('.jed'):
        if jed_bits is None:
            jed_bits = device.svf_to_jed(svf_bits)
        write_jed(args.output, jed_bits, comment=comment)
    elif args.output.name.lower().endswith('.svf'):
        if svf_bits is None:
            svf_bits = device.jed_to_svf(jed_bits)
        write_svf(args.output, svf_bits, device, comment=comment,
                  operation=args.operation, secure=args.secure, flow=args.flow,
                  security=security)
    else:
        assert False


if __name__ == '__main__':
    main()
