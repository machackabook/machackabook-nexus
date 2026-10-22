import copy
import importlib.util
import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("gaia_net", ROOT / "tools" / "gaia_net.py")
gaia = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gaia)


class NetworkGenesisTests(unittest.TestCase):
    def setUp(self):
        self.site = gaia.read_json("network/site.json")
        self.routines = gaia.read_json("network/routines.json")
        self.lock = gaia.read_json("network/binaries.lock.json")

    def check(self):
        return gaia.validate(self.site, self.routines, self.lock)

    def test_valid_baseline_is_only_planned(self):
        result = self.check()
        self.assertEqual(result["zones"], 11)
        self.assertFalse(result["production_verified"])
        self.assertEqual(len(result["routine_order"]), 10)

    def test_networks_cannot_overlap(self):
        self.site["zones"][1]["cidr"] = self.site["zones"][0]["cidr"]
        with self.assertRaises(AssertionError):
            self.check()

    def test_protected_hosts_remain_upstream(self):
        self.site["protected"][0]["ip"] = "10.77.10.33"
        with self.assertRaises(AssertionError):
            self.check()

    def test_duplicate_device_address_rejected(self):
        self.site["devices"][1]["ip"] = self.site["devices"][0]["ip"]
        with self.assertRaises(AssertionError):
            self.check()

    def test_port_collision_rejected(self):
        self.site["ports"][1]["port"] = "LAN1"
        self.site["ports"][1]["device"] = "ATT-FIBER"
        with self.assertRaises(AssertionError):
            self.check()

    def test_routine_cycles_rejected(self):
        self.routines["routine_table"][0]["requires"] = ["R90"]
        with self.assertRaises(gaia.GateError):
            self.check()

    def test_unpinned_firmware_host_rejected(self):
        self.lock["artifacts"][0]["url"] = "https://some-other-host.invalid/image"
        with self.assertRaises(AssertionError):
            self.check()

    def test_first_routine_is_discovery(self):
        self.assertEqual(self.check()["routine_order"][0], "R00")


if __name__ == "__main__":
    unittest.main()
