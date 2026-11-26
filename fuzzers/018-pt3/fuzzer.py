from bitarray import bitarray

from util import database, toolchain, bitdiff, progress, pterms


with database.transact() as db:
    for device_name, device in db.items():
        progress(device_name)

        package, pinout = next(iter(device['pins'].items()))
        for macrocell_name, macrocell in device['macrocells'].items():
            progress(1)
            if macrocell['pad'] not in pinout:
                # Not bonded out: use a flip-flop node in the macrocell instead of its pin.
                macrocell['pterm_ranges']['PT3'] = pterms.buried_range(
                    device_name, device, package, pinout, macrocell_name,
                    "DFFAR dff(.CLK(1'b0), .D(1'b0), .AR({x}), .Q(Q));")
                continue

            def run(code):
                return toolchain.run(
                    f"module top(input CLK1, CLK2, output O); "
                    f"{code} "
                    f"endmodule",
                    {
                        "CLK1": pinout['C1'],
                        "CLK2": pinout['C2'],
                        "O": pinout[macrocell['pad']],
                    },
                    f"{device_name}-{package}")

            # Inactive bits of an active PT are 1, so ORing two different bitstreams that each
            # have two different inputs active in one PT produces an all-ones pattern in that PT.
            f_pta = run(f"DFFAR dff(.CLK(1'b0), .D(1'b0), .AR(CLK1), .Q(O));")
            f_ptb = run(f"DFFAR dff(.CLK(1'b0), .D(1'b0), .AR(CLK2), .Q(O));")
            f_pt = f_pta | f_ptb

            pt_range = range(*device['ranges']['pterms'])
            pt_fuses = list(f_pt[pt_range.start:pt_range.stop].search(bitarray([1])))
            assert len(pt_fuses) == 96, \
                   f"found {pt_fuses} PT fuses, expected 96"
            assert pt_fuses == list(range(min(pt_fuses), max(pt_fuses) + 1)), \
                   f"PT fuses not contiguous"

            device['macrocells'][macrocell_name]['pterm_ranges']['PT3'] = \
                [min(pt_fuses), max(pt_fuses) + 1]
