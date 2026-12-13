#!/usr/bin/env python3
"""Tests for the pure logic in kde-lid-layout-guard.py.

The output lists are copied from real setups in ~/.config/kwinoutputconfig.json
(connector names and priorities as KWin stored them). Run with:

    python3 -m unittest -v test_kde_lid_layout_guard.py
"""

import importlib.util
import pathlib
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).parent
_spec = importlib.util.spec_from_file_location(
    "guard", HERE / "kde-lid-layout-guard.py")
guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(guard)


def out(name, enabled, priority, x):
    return {"name": name, "connected": True, "enabled": enabled,
            "priority": priority, "pos": {"x": x, "y": 0}, "scale": 1}


class LidClosedLayoutTests(unittest.TestCase):
    def test_setup9_panel_on_holding_primary(self):
        # setup 9: lid closed, internal panel on and primary, external secondary
        outs = [out("eDP-1", True, 1, 0), out("DP-1", True, 2, 1920)]
        self.assertTrue(guard.violations(outs))
        args, _ = guard.plan(outs)
        self.assertEqual(args, ["output.eDP-1.disable", "output.DP-1.priority.1"])
        self.assertFalse(guard.verify(outs)[0])

    def test_setup5_no_primary(self):
        # setup 5: lid closed, panel off, single external stuck at priority 2
        outs = [out("eDP-1", False, 1, 0), out("DP-6", True, 2, 2304)]
        args, _ = guard.plan(outs)
        self.assertEqual(args, ["output.DP-6.priority.1"])
        # geometry must not be rewritten as a side effect
        self.assertFalse(any("position" in a for a in args))

    def test_correct_lid_closed_layout_is_left_alone(self):
        # setup 11 after repair: panel off, exactly one external at priority 1
        outs = [out("eDP-1", False, 1, 0), out("DP-1", True, 1, 0)]
        self.assertEqual(guard.violations(outs), [])
        self.assertEqual(guard.plan(outs)[0], [])
        self.assertTrue(guard.verify(outs)[0])

    def test_no_external_connected_does_nothing(self):
        # disabling the panel here would leave a session with zero outputs
        outs = [out("eDP-1", True, 1, 0)]
        self.assertEqual(guard.violations(outs), [])
        self.assertEqual(guard.plan(outs)[0], [])

    def test_duplicate_primaries_are_resolved_not_ignored(self):
        # two enabled externals both at priority 1: plan() and verify() must agree
        outs = [out("eDP-1", True, 1, 0), out("DP-2", True, 1, 1920),
                out("DP-1", True, 1, 4480)]
        self.assertTrue(guard.violations(outs))
        self.assertFalse(guard.verify(outs)[0])
        args, _ = guard.plan(outs)
        self.assertEqual(args, ["output.eDP-1.disable",
                                "output.DP-1.priority.2",
                                "output.DP-2.priority.1"])

    def test_repair_stops_when_lid_reopens_midway(self):
        # the safety check: a repair must not land after the lid is open again
        with mock.patch.object(guard, "lid_closed", side_effect=[True, False]), \
             mock.patch.object(guard, "read_outputs", return_value=[]), \
             mock.patch.object(guard, "plan",
                               return_value=(["output.eDP-1.disable"], "panel enabled")), \
             mock.patch.object(guard, "verify", return_value=(False, "not settled")), \
             mock.patch.object(guard, "subprocess") as fake_subprocess:
            self.assertTrue(guard.enforce())
            fake_subprocess.run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
