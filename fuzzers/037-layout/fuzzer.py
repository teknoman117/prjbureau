from util import database, layout, toolchain, progress


# This step names fuses that no fit has shown one by one. A macrocell whose pad has a pin in no
# package (32 of the ATF1508AS) is left by the fuzzers without d_mux, dfast_mux and low_power:
# they find those through the macrocell's pin. Their fuses are named here by the rule that the
# fuses of every option found by the fuzzers follow (util.layout, notes/layout.txt): the place
# of an option's fuse in a macrocell's rows and columns depends on the option, on the parity of
# the macrocell's index in its block and on the half of the device, and on nothing else. The
# values of an option are those that the macrocells of the same parity and half have.
#
# Nothing is written unless the checks of `layout.derivation` hold (the rule without exception,
# the placed fuses named by nothing, the macrocell range filled exactly, o_mux and dfast_mux on
# one fuse, one table of values in a class), and unless one fit agrees: with low power for the
# whole design (`MC_power = on`) the fitter sets the low_power fuse of every macrocell, and the
# fuses that this changes have to be the low_power fuses that the fuzzers named and the ones
# placed here, and no other. That vouches for the low_power fuses placed here as a set, not for
# which is whose.
#
# The device's `derived` node lists what is named this way, so that it can be told from what
# the fuzzers found (docs/schema.rst). The output buffer's options of these macrocells
# (oe_mux, o_mux, output_driver, slew_rate), which the rule places as well, are not named.

with database.transact() as db:
    for device_name, device in db.items():
        progress(device_name)
        leaves = layout.derive(device)
        device.pop('derived', None)
        if not leaves:
            continue

        package, pinout = next(iter(device['pins'].items()))
        node = 601 + list(device['macrocells']).index(next(iter(leaves)))
        def run(properties):
            return toolchain.run(
                f"#$ PINS 1 CLK1+:{pinout['C1']}\n#$ NODES 1 ff+:{node}\n" + properties +
                ".i 1\n.o 2\n.type f\n.ilb CLK1\n.ob ff.REG ff.C\n.phase 11\n.p 1\n1 10\n.e\n",
                None,
                f"{device_name}-{package}",
                format='tt')
        f_off = run("")
        f_on = run("#$ PROPERTY ATMEL MC_power = on\n")
        changed = {fuse for fuse in range(len(f_off)) if f_off[fuse] != f_on[fuse]}
        low_power = {}
        for macrocell_name, macrocell in device['macrocells'].items():
            option = leaves.get(macrocell_name, macrocell)['low_power']
            low_power[option['fuses'][0]] = option['values']
        assert changed == set(low_power), \
               f"low power for the whole design changes {len(changed)} fuses, " \
               f"{len(changed ^ set(low_power))} of them not the low_power fuses"
        assert all((f_off[fuse], f_on[fuse]) == (values['off'], values['on'])
                   for fuse, values in low_power.items())

        for macrocell_name, options in leaves.items():
            device['macrocells'][macrocell_name].update(options)
        device['derived'] = {
            'macrocells': {macrocell_name: list(options)
                           for macrocell_name, options in leaves.items()},
        }
