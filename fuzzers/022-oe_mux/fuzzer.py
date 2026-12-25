import subprocess

from util import database, toolchain, bitdiff, progress


with database.transact() as db:
    for device_name, device in db.items():
        progress(device_name)

        package, pinout = next(iter(device['pins'].items()))
        goe_muxes = {name: switch['mux']
                     for name, switch in device['globals'].items()
                     if name.startswith('GOE')}

        all_goe_choices = set()
        unique_goe_choices = set()
        for goe_name, goe_mux in goe_muxes.items():
            for goe_choice in goe_mux['values']:
                if goe_choice in unique_goe_choices:
                    unique_goe_choices.remove(goe_choice)
                elif goe_choice not in all_goe_choices:
                    unique_goe_choices.add(goe_choice)
                all_goe_choices.add(goe_choice)

        for macrocell_name, macrocell in device['macrocells'].items():
            if macrocell['pad'] not in pinout:
                progress()
                print(f"Skipping {macrocell_name} on {device_name} because it is not bonded out")
                continue
            else:
                progress(1)

            goe_pads = []
            goe_pad_muxes = {}
            goe_fb_muxes = {}
            for goe_name, goe_mux in goe_muxes.items():
                for goe_choice in goe_mux['values']:
                    if not goe_choice.endswith('_PAD'): continue
                    if goe_choice[:-4] == macrocell['pad']: continue
                    if goe_choice not in unique_goe_choices: continue
                    goe_pads.append(goe_choice)
                    goe_pad_muxes[goe_name] = goe_choice
                    break
                else:
                    progress()
                    print(f"GOE mux {goe_name} is only connected to pad {macrocell['pad']}!")
                    if not toolchain.has_aprim:
                        # Another driver of this GOE mux, then: a pad that it shares with other
                        # GOE muxes, or a node (with TT2 input the fitter lets a node drive a
                        # GOE mux: 021-goe_mux).
                        goe_fb_muxes[goe_name] = [
                            goe_choice for goe_choice in goe_mux['values']
                            if goe_choice not in ('GND0', 'GND1')
                            and goe_choice not in unique_goe_choices
                            and goe_choice[:-4] != macrocell['pad']
                            and goe_choice.endswith('_PAD')
                        ] + [
                            goe_choice for goe_choice in goe_mux['values']
                            if goe_choice.endswith('_FB') and goe_choice in unique_goe_choices
                            and goe_choice[:-3] != macrocell_name
                        ]

            if (len(goe_pad_muxes) + sum(1 for choices in goe_fb_muxes.values() if choices)
                    < len(goe_muxes)):
                print(f"Skipping OE mux fuzzing for {macrocell_name} on {device_name}!")
                continue

            def run(code, **kwargs):
                return toolchain.run(
                    f"module top(input CLK1, {', '.join(goe_pads)}, output O); "
                    f"wire Y; OR{len(goe_pads)+1} o({', '.join(goe_pads)}, CLK1, Y); "
                    f"{code} "
                    f"endmodule",
                    {
                        'O': pinout[macrocell['pad']],
                        'CLK1': pinout['C1'],
                        **{
                            goe_pad: pinout[goe_pad[:-4]]
                            for goe_pad in goe_pads
                        },
                    },
                    f"{device_name}-{package}",
                    **kwargs)

            nodes = {}

            for goe_name, goe_pad in goe_pad_muxes.items():
                goe_mux = goe_muxes[goe_name]
                f_goe = run(f"TRI t(Y, {goe_pad}, O);", strategy={"Global_OE": goe_pad})
                for offset, goe_mux_fuse in enumerate(goe_mux['fuses']):
                    # We know what the GOE mux choice is.
                    assert f_goe[goe_mux_fuse] == (goe_mux['values'][goe_pad] >> offset) & 1
                    f_goe[goe_mux_fuse] = 1 # don't care
                nodes[goe_name] = f_goe

            if toolchain.has_aprim:
                f_gnd = run(f"wire BY; BIBUF b(Y, 1'b0, BY, O);")
                nodes['GND'] = f_gnd

            # The VCC choice of OE mux is shared with PT5 choice; if pt5_func is as, or
            # pt5_func is oe but pt5_mux is sum, then it is VCC, otherwise it is PT5.
            # Choosing pure VCC is a bit annoying (it switches pt5_func and/or pt5_mux depending
            # on how you do it), so choose PT5 and mask out the PT5 fuses instead.
            f_vcc = run(f"wire BY; BIBUF b(Y, CLK1, BY, O);")
            for pt5_fuse in range(*device['macrocells'][macrocell_name]['pterm_ranges']['PT5']):
                f_vcc[pt5_fuse] = 0 # don't care
            nodes['VCC_pt5'] = f_vcc

            oe_mux = bitdiff.describe(3, nodes)
            if not toolchain.has_aprim:
                # With TT2 input, an output whose enable is never true is fitted as one that is
                # always enabled (and with another pt5_func), so the design above does not give
                # the GND choice. A pad that is only an input does: its output driver is off.
                for other_macrocell in device['macrocells'].values():
                    if other_macrocell['pad'] != macrocell['pad'] and other_macrocell['pad'] in pinout:
                        break
                else:
                    assert False
                f_in = toolchain.run(
                    f"module top(input I, output O); BUF b(I, O); endmodule",
                    {
                        'I': pinout[macrocell['pad']],
                        'O': pinout[other_macrocell['pad']],
                    },
                    f"{device_name}-{package}")
                gnd = sum(f_in[fuse] << n for n, fuse in enumerate(oe_mux['fuses']))
                assert gnd not in oe_mux['values'].values(), \
                       f"an input pad has the OE mux choice of an output"
                oe_mux['values'] = dict(sorted({**oe_mux['values'], 'GND': gnd}.items()))

            for goe_name, goe_choices in goe_fb_muxes.items():
                # This GOE mux has no pad of its own to drive it but the macrocell's. Another
                # driver does it: a pad that it shares with other GOE muxes, while those are kept
                # busy enabling other outputs from pads of their own, or a node. Such a design
                # has more in it than this macrocell, so the choice is read from it, at the fuses
                # found above, once the fitter is seen to have used the GOE muxes as meant.
                def spare_pads(count, used):
                    pads = [other_macrocell['pad']
                            for other_macrocell_name, other_macrocell in device['macrocells'].items()
                            if other_macrocell['pad'] in pinout
                            and other_macrocell['pad'] not in used
                            and f"{other_macrocell_name}_FB" not in goe_choices]
                    assert len(pads) >= count
                    return pads[:count]

                def run_pad(goe_choice):
                    # the other GOE muxes that have this pad, each with a pad of its own
                    blockers = {}
                    for other_goe_name, other_goe_mux in goe_muxes.items():
                        if other_goe_name != goe_name and goe_choice in other_goe_mux['values']:
                            if other_goe_name not in goe_pad_muxes:
                                return None, None
                            blockers[other_goe_name] = goe_pad_muxes[other_goe_name]
                    drivers = [goe_choice, *blockers.values()]
                    outputs = spare_pads(len(blockers), {macrocell['pad'], *(d[:-4] for d in drivers)})
                    fuses = toolchain.run(
                        f"module top(input CLK1, {', '.join(drivers)}, "
                        f"output O, {', '.join(f'P{n}' for n in range(len(blockers)))}); "
                        f"wire Y; OR{len(drivers)+1} o({', '.join(drivers)}, CLK1, Y); "
                        f"TRI t(Y, {goe_choice}, O); " +
                        " ".join(f"TRI t{n}(Y, {blocker}, P{n});"
                                 for n, blocker in enumerate(blockers.values())) +
                        f" endmodule",
                        {
                            'O': pinout[macrocell['pad']],
                            'CLK1': pinout['C1'],
                            **{driver: pinout[driver[:-4]] for driver in drivers},
                            **{f"P{n}": pinout[pad] for n, pad in enumerate(outputs)},
                        },
                        f"{device_name}-{package}",
                        strategy={"Global_OE": ",".join(drivers)})
                    return fuses, {goe_name: goe_choice, **blockers}

                def run_node(goe_choice):
                    node = 601 + list(device['macrocells']).index(goe_choice[:-3])
                    output, = spare_pads(1, {macrocell['pad'],
                                             device['macrocells'][goe_choice[:-3]]['pad']})
                    fuses = toolchain.run(
                        f"#$ PINS 5 CLK1+:{pinout['C1']} CLK2+:{pinout['C2']} E1+:{pinout['E1']} "
                        f"O+:{pinout[macrocell['pad']]} P+:{pinout[output]}\n"
                        f"#$ PROPERTY ATMEL Global_OE = O\n"
                        f"#$ PROPERTY ATMEL OE_node = {node}\n"
                        f".i 3\n.o 4\n.type f\n.ilb CLK1 CLK2 E1\n.ob O O.OE P P.OE\n"
                        f".phase 1111\n.p 2\n1-- 1010\n-00 0101\n.e\n",
                        None,
                        f"{device_name}-{package}",
                        strategy={'logic_doubling': 'on'},
                        format='tt')
                    return fuses, {goe_name: goe_choice}

                for goe_choice in goe_choices:
                    try:
                        f_other, expected = (run_pad if goe_choice.endswith('_PAD')
                                             else run_node)(goe_choice)
                    except subprocess.CalledProcessError:
                        continue
                    if f_other is not None and all(
                            all(f_other[fuse] == (mux['values'][expected.get(name, 'GND1')]
                                                  >> offset) & 1
                                for offset, fuse in enumerate(mux['fuses']))
                            for name, mux in goe_muxes.items()):
                        break
                else:
                    oe_mux = None
                    break
                value = sum(f_other[fuse] << n for n, fuse in enumerate(oe_mux['fuses']))
                assert value not in oe_mux['values'].values(), \
                       f"{goe_name} has the OE mux choice of another source"
                oe_mux['values'] = dict(sorted({**oe_mux['values'], goe_name: value}.items()))
            if oe_mux is None:
                print(f"Skipping OE mux fuzzing for {macrocell_name} on {device_name}: "
                      f"the fitter drives {goe_name} from nothing but its pad!")
                continue

            macrocell.update({
                'oe_mux': oe_mux,
            })
