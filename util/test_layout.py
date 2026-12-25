import copy
import json
import unittest

from . import database, layout


class DeriveTestCase(unittest.TestCase):
    """The leaves that fuzzers/037-layout names by the layout rule (`layout.derive`)."""

    @classmethod
    def setUpClass(cls):
        cls.db = database.load()

    def stripped(self, device_name):
        """The device without the leaves that its `derived` node lists, and without the node."""
        device = copy.deepcopy(self.db[device_name])
        for macrocell_name, option_names in device.pop('derived', {'macrocells': {}})[
                'macrocells'].items():
            for option_name in option_names:
                del device['macrocells'][macrocell_name][option_name]
        return device

    def test_list_is_what_the_rule_names(self):
        for device_name, device in self.db.items():
            leaves = layout.derive(device)
            if not leaves:
                self.assertNotIn('derived', device)
                continue
            self.assertEqual(device['derived']['macrocells'],
                             {macrocell_name: list(layout.DERIVED_OPTIONS)
                              for macrocell_name in layout.pinless(device)})
            self.assertEqual(list(device['derived']['macrocells']), list(leaves))

    def test_only_the_atf1508as(self):
        self.assertEqual([name for name, device in self.db.items() if 'derived' in device],
                         ['ATF1508AS'])
        self.assertEqual(len(self.db['ATF1508AS']['derived']['macrocells']), 32)

    def test_fitted_is_the_database_without_the_list(self):
        for device_name, device in self.db.items():
            self.assertEqual(layout.fitted(device), self.stripped(device_name))

    def test_database_is_stripped_database_and_step(self):
        # as fuzzers/037-layout writes it
        for device_name in self.db:
            device = self.stripped(device_name)
            leaves = layout.derive(device)
            for macrocell_name, options in leaves.items():
                for option_name in options:
                    self.assertNotIn(option_name, device['macrocells'][macrocell_name])
                device['macrocells'][macrocell_name].update(options)
            if leaves:
                device['derived'] = {'macrocells': {name: list(options)
                                                    for name, options in leaves.items()}}
            if 'measured' in device:
                # the step after this one (fuzzers/038-goe_survey) puts its node last again
                device['measured'] = device.pop('measured')
            self.assertEqual(device, self.db[device_name])
            self.assertEqual(json.dumps(device), json.dumps(self.db[device_name]))

    def test_step_twice(self):
        for device_name, device in self.db.items():
            self.assertEqual(layout.derive(device), layout.derive(self.stripped(device_name)))

    def test_fuses_are_new_and_shared_as_elsewhere(self):
        device = self.stripped('ATF1508AS')
        named = set()
        for macrocell in device['macrocells'].values():
            for option in macrocell.values():
                if isinstance(option, dict) and 'fuses' in option:
                    named.update(option['fuses'])
        leaves = layout.derive(device)
        fuses = [fuse for options in leaves.values() for option in options.values()
                 for fuse in option['fuses']]
        self.assertEqual(len(fuses), 96)
        self.assertEqual(len(set(fuses)), 96)
        self.assertFalse(set(fuses) & named)
        first, last = device['ranges']['macrocells']
        self.assertTrue(all(first <= fuse < last for fuse in fuses))

    def test_numbers(self):
        found = layout.derivation(self.db['ATF1508AS'])
        self.assertEqual((found['known'], found['named'], found['placed'], found['empty'],
                          found['region']), (2848, 2816, 256, 768, 3840))
        self.assertEqual(found['lacking'], ['d_mux', 'dfast_mux', 'low_power', 'o_mux',
                                            'oe_mux', 'output_driver', 'slew_rate'])

    def refused(self, message, change):
        device = self.stripped('ATF1508AS')
        change(device)
        with self.assertRaisesRegex(layout.LayoutError, message):
            layout.derive(device)

    def test_refuses_a_fuse_off_the_rule(self):
        def change(device):
            macrocells = device['macrocells']
            macrocells['MC1']['d_mux']['fuses'] = macrocells['MC3']['d_mux']['fuses']
        self.refused("more than one place", change)

    def test_refuses_a_placed_fuse_named_already(self):
        fuse = self.db['ATF1508AS']['macrocells']['MC2']['low_power']['fuses'][0]
        def change(device):
            device['globals']['mystery'] = {'fuses': [fuse], 'values': {'off': 1, 'on': 0}}
        self.refused("named already", change)

    def test_refuses_values_that_differ_in_a_class(self):
        def change(device):
            device['macrocells']['MC1']['low_power']['values'] = {'off': 1, 'on': 0}
        self.refused("do not agree on the values of low_power", change)

    def test_refuses_o_mux_apart_from_dfast_mux(self):
        # everywhere, so that the rule still holds
        def change(device):
            for macrocell in device['macrocells'].values():
                if 'o_mux' in macrocell:
                    macrocell['o_mux']['fuses'], macrocell['slew_rate']['fuses'] = \
                        macrocell['slew_rate']['fuses'], macrocell['o_mux']['fuses']
        self.refused("o_mux and dfast_mux of MC1 are not one fuse", change)

    def test_refuses_a_macrocell_with_a_pin_that_lacks_an_option(self):
        def change(device):
            del device['macrocells']['MC1']['slew_rate']
        self.refused("not the ones without a pin", change)

    def test_refuses_a_pinless_macrocell_that_lacks_other_options(self):
        def change(device):
            del device['macrocells']['MC2']['pt1_mux']
        self.refused("do not all lack the same options", change)

    def test_refuses_a_range_that_is_not_filled(self):
        # an option that no macrocell has leaves fuses of the range that are neither named nor
        # placed
        def change(device):
            for macrocell in device['macrocells'].values():
                del macrocell['pt1_mux']
        self.refused("not the whole macrocell range", change)
