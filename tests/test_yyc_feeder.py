import json
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = Path(os.environ.get("LAGOON_UPSTREAM", "/home/claude/src/Krabs-Lagoon"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(UPSTREAM))
import yyc_feeder as y  # noqa: E402
from snapshot import public_id  # noqa: E402

NOW = 1_800_000_000_000
STATE = {
    "nodes": [
        {"num": 0x10, "id": "!00000010", "long": "Nose Hill Router", "short": "NHR", "role": 11, "lat": 51.1, "lon": -114.1,
         "last": NOW - 60_000, "nets": ["YYC", "Canadaverse"], "gw": True, "gwLast": NOW - 60_000},
        {"num": 0x11, "id": "!00000011", "long": "Vince Pager", "short": "VP", "role": 1, "last": NOW - 3_600_000, "nets": ["YYC"]},
        {"num": 0x12, "id": "!00000012", "long": None, "short": "ab12", "role": None, "last": NOW - 120_000, "nets": ["YYC"]},
        {"num": 0x13, "id": "!00000013", "long": "Toronto", "role": 0, "last": NOW, "nets": ["Canadaverse"]},
        {"num": 0x14, "id": "!00000014", "long": "Old", "role": 0, "last": NOW - 9 * y.DAY, "nets": ["YYC"]},
    ],
    "links": [
        {"a": 0x10, "b": 0x11, "kind": "rf", "t": NOW - 1000, "nets": ["YYC"]},
        {"a": 0x11, "b": 0x10, "kind": "trace", "t": NOW - 2000, "nets": ["YYC"]},
        {"a": 0x10, "b": 0x13, "kind": "rf", "t": NOW, "nets": ["Canadaverse"]},
    ],
    "events": [[NOW - 1000, 0x10, -1, "YYC"], [NOW - 2000, 0x11, -1, "YYC"], [NOW, 0x13, -1, "Canadaverse"],
               [NOW - 2 * y.DAY, 0x10, -1, "YYC"]],
}


class YycFeederTests(unittest.TestCase):
    def setUp(self):
        self.snap = y.build(STATE, public_id, NOW)
        self.by = {n["name"]: n for n in self.snap["nodes"]}

    def test_only_recent_yyc_nodes(self):
        self.assertEqual(set(self.by), {"Nose Hill Router", "Vince Pager", "Meshtastic ab12"})

    def test_role_islands_and_exact_roles(self):
        self.assertEqual((self.by["Nose Hill Router"]["cluster"], self.by["Nose Hill Router"]["mtRole"]), ("YYC Routers", "ROUTER_LATE"))
        self.assertEqual((self.by["Vince Pager"]["cluster"], self.by["Vince Pager"]["mtGroup"]), ("YYC Clients", "client_mute"))
        self.assertEqual((self.by["Meshtastic ab12"]["cluster"], self.by["Meshtastic ab12"]["mtGroup"]), ("YYC Others", "unknown"))
        self.assertTrue(self.by["Nose Hill Router"]["observer"])

    def test_links_yyc_only_and_deduplicated(self):
        self.assertEqual(len(self.snap["links"]), 1)

    def test_stats(self):
        self.assertEqual(self.snap["stats"]["activeObservers"], 1)
        self.assertEqual(self.snap["stats"]["totalPackets"], 2)

    def test_privacy(self):
        text = json.dumps(self.snap)
        for bad in ["!000000", "51.1", "114.1", "lat", "lon", "Canadaverse", "Toronto"]:
            self.assertNotIn(bad, text)


if __name__ == "__main__":
    unittest.main()
