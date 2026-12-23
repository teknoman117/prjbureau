from util import database, toolchain, bitdiff, buried, progress


with database.transact() as db:
    for device_name, device in db.items():
        progress(device_name)

        package, pinout = next(iter(device['pins'].items()))
        for macrocell_name, macrocell in device['macrocells'].items():
            progress(1)

            if buried.needed(device, pinout):
                # A flip-flop node with PT5 as its async set, and one that has none: without a
                # pin there is no output enable for PT5 to be, but the fitter leaves the option
                # at `oe` wherever PT5 is not the async set (the bonded macrocells show it).
                def run_node(code):
                    return buried.run(device_name, device, package, pinout, macrocell_name, code)
                with_node = {
                    'pt5_func':
                        bitdiff.describe(1, {
                            'as': run_node(f"DFFAS dff(.CLK(CLK2), .AS(R), .D(R), .Q(Q));"),
                            'oe': run_node(f"DFF dff(.CLK(CLK2), .D(R), .Q(Q));"),
                        }, scope=range(*device['ranges']['macrocells'])),
                }
                if macrocell['pad'] not in pinout:
                    macrocell.update(with_node)
                    continue
            elif macrocell['pad'] not in pinout:
                print(f"Skipping {macrocell_name} on {device_name} because it is not bonded out")
                continue

            def run(code):
                return toolchain.run(
                    f"module top(input C2, R, output Q); {code} endmodule",
                    {
                        'C2': pinout['C2'],
                        'R': pinout['R'],
                        'Q': pinout[macrocell['pad']],
                    },
                    f"{device_name}-{package}")

            f_as = run(f"DFFAS x(.CLK(C2), .AS(R), .D(R), .Q(Q));")
            f_oe = run(f"wire X; DFF x(.CLK(C2), .D(R), .Q(X)); "
                       f"BUFTH t(.A(X), .ENA(R), .Q(Q));")

            # http://ww1.microchip.com/downloads/en/DeviceDoc/Atmel-3614-CPLD-ATF15-Overview.pdf
            macrocell.update({
                'pt5_func':
                    bitdiff.describe(1, {'as': f_as, 'oe': f_oe})
            })
            if buried.needed(device, pinout):
                buried.check(macrocell_name, 'pt5_func', macrocell['pt5_func'],
                             with_node['pt5_func'])
