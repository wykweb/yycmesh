import os
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = Path(os.environ.get("LAGOON_UPSTREAM", "/home/claude/src/Krabs-Lagoon"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(UPSTREAM))
import mt_feeder as m  # noqa: E402
from snapshot import public_id  # noqa: E402

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes  # noqa: E402

NOW = 1_800_000_000_000


# --- tiny protobuf encoder for building real-format packets
def vint(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def fv(num, val):  # varint field
    return vint(num << 3) + vint(val)


def fb(num, data):  # length-delimited field
    data = data.encode() if isinstance(data, str) else data
    return vint(num << 3 | 2) + vint(len(data)) + data


def f32(num, val):  # fixed32 field
    return vint(num << 3 | 5) + struct.pack("<I", val)


def data_msg(port, payload, request_id=None):
    out = fv(1, port) + fb(2, payload)
    return out + (f32(6, request_id) if request_id else b"")


def envelope(frm, pid, data=None, encrypted=None, to=0xFFFFFFFF, hop_start=3, hop_limit=3, gateway="!0000beef",
             key=m.DEFAULT_PSK):
    pkt = f32(1, frm) + f32(2, to) + f32(6, pid) + fv(9, hop_limit) + fv(15, hop_start)
    if encrypted is not None:
        nonce = struct.pack("<QI", pid, frm) + b"\0" * 4
        enc = Cipher(algorithms.AES(key), modes.CTR(nonce)).encryptor()
        pkt += fb(5, enc.update(encrypted) + enc.finalize())
    elif data is not None:
        pkt += fb(4, data)
    return fb(1, pkt) + fb(2, "LongFast") + fb(3, gateway)


def user(num, long_name, short, role=0):
    return fb(1, f"!{num:08x}") + fb(2, long_name) + fb(3, short) + (fv(7, role) if role else b"")


class DecodeTests(unittest.TestCase):
    def test_encrypted_nodeinfo_default_key(self):
        mesh = m.Mesh()
        body = data_msg(m.PORT_NODEINFO, user(0x1234ABCD, "Calgary Router", "CRT", role=2))
        mesh.ingest("msh/CA/AB/2/e/LongFast/!0000beef", envelope(0x1234ABCD, 7, encrypted=body), NOW)
        n = mesh.nodes[0x1234ABCD]
        self.assertEqual((n["name"], n["short"], n["role"]), ("Calgary Router", "CRT", 2))
        self.assertIn("Alberta", n["prov"])
        self.assertTrue(mesh.nodes[0x0000BEEF]["gw"])

    def test_private_channel_counts_as_heard_only(self):
        mesh = m.Mesh()
        body = data_msg(m.PORT_NODEINFO, user(0x22, "Secret", "SEC"))
        mesh.ingest("msh/CA/BC/2/e/TUSW2/!0000beef", envelope(0x22, 9, encrypted=body, key=os.urandom(16)), NOW)
        self.assertIsNone(mesh.nodes[0x22]["name"])
        self.assertIn("British Columbia", mesh.nodes[0x22]["prov"])

    def test_nodeinfo_must_match_sender(self):
        mesh = m.Mesh()
        body = data_msg(m.PORT_NODEINFO, user(0x99, "Spoof", "SP"))
        mesh.ingest("msh/CA/AB/2/e/LongFast/!0000beef", envelope(0x55, 3, data=body), NOW)
        self.assertIsNone(mesh.nodes[0x55]["name"])

    def test_direct_reception_makes_link_but_relayed_does_not(self):
        mesh = m.Mesh()
        mesh.ingest("msh/CA/AB/2/e/LongFast/!0000beef", envelope(0x10, 1, data=data_msg(1, b"x"), hop_start=3, hop_limit=3), NOW)
        mesh.ingest("msh/CA/AB/2/e/LongFast/!0000beef", envelope(0x11, 2, data=data_msg(1, b"x"), hop_start=3, hop_limit=1), NOW)
        self.assertEqual(set(mesh.links), {f"{0x10}-{0xbeef}"})

    def test_neighborinfo_and_traceroute_links(self):
        mesh = m.Mesh()
        ni = fv(1, 0x30) + fb(4, fv(1, 0x31)) + fb(4, fv(1, 0x32))
        mesh.ingest("msh/CA/ON/2/e/LongFast/!0000beef", envelope(0x30, 4, data=data_msg(m.PORT_NEIGHBORINFO, ni), hop_limit=1), NOW)
        route = f32(1, 0x41) + f32(1, 0x42)
        mesh.ingest("msh/CA/ON/2/e/LongFast/!0000beef",
                    envelope(0x43, 5, data=data_msg(m.PORT_TRACEROUTE, route, request_id=99), to=0x40, hop_limit=1), NOW)
        keys = set(mesh.links)
        for a, b in [(0x30, 0x31), (0x30, 0x32), (0x40, 0x41), (0x41, 0x42), (0x42, 0x43)]:
            self.assertIn(f"{min(a, b)}-{max(a, b)}", keys)

    def test_mapreport_unencrypted(self):
        mesh = m.Mesh()
        mr = fb(1, "Edmonton Hill") + fb(2, "EH") + fv(3, 4) + f32(9, 535000000)
        mesh.ingest("msh/CA/AB/2/map/", envelope(0x77, 6, data=data_msg(m.PORT_MAPREPORT, mr), gateway="!00000077"), NOW)
        self.assertEqual((mesh.nodes[0x77]["name"], mesh.nodes[0x77]["role"]), ("Edmonton Hill", 4))

    def test_garbage_and_json_ignored(self):
        mesh = m.Mesh()
        mesh.ingest("msh/CA/AB/2/e/LongFast/!0000beef", b"\xff\xff\xff", NOW)
        mesh.ingest("msh/CA/AB/2/json/LongFast/!0000beef", b'{"from":1}', NOW)
        self.assertEqual(mesh.nodes, {})


def sf(num, val):  # sfixed32 field
    return vint(num << 3 | 5) + struct.pack("<i", val)


class ProvinceTests(unittest.TestCase):
    def test_province_at_cities(self):
        for (lat, lon), want in {(51.05, -114.07): "Alberta", (53.55, -113.49): "Alberta", (49.28, -123.12): "British Columbia",
                                 (50.45, -104.61): "Saskatchewan", (49.9, -97.14): "Manitoba", (43.65, -79.38): "Ontario",
                                 (45.42, -75.69): "Ontario", (45.5, -73.57): "Quebec", (46.81, -71.21): "Quebec",
                                 (45.96, -66.64): "New Brunswick", (44.65, -63.57): "Nova Scotia", (46.24, -63.13): "PEI",
                                 (47.56, -52.71): "Newfoundland", (60.72, -135.05): "Yukon", (62.45, -114.37): "NWT",
                                 (63.75, -68.52): "Nunavut"}.items():
            self.assertEqual(m.province_at(lat, lon), want, (lat, lon))
        self.assertIsNone(m.province_at(40.7, -74.0))  # New York

    def test_generic_island_name(self):
        mesh = m.Mesh()
        mesh.ingest("msh/CA/2/e/LongFast/!0000beef", envelope(0x61, 3, data=data_msg(1, b"x"), hop_limit=1), NOW)
        clusters = {n["cluster"] for n in m.snapshot(mesh, public_id, NOW)["nodes"]}
        self.assertEqual(clusters, {"Canada (msh/CA)"})

    def test_name_seed_fills_only_unnamed_and_only_heard_nodes(self):
        mesh = m.Mesh()
        mesh.ingest("msh/CA/AB/2/e/LongFast/!0000beef",
                    envelope(0x10, 1, encrypted=data_msg(m.PORT_NODEINFO, user(0x10, "Own Name", "OWN", role=2))), NOW)
        mesh.ingest("msh/CA/AB/2/e/LongFast/!0000beef", envelope(0x11, 2, data=data_msg(1, b"x"), hop_limit=1), NOW)
        mesh.apply_seed({0x10: ("Seed Name", "SD", 0), 0x11: ("Calgary Hill", "CH", 11), 0x999: ("Elsewhere", "EL", 0)})
        self.assertEqual(mesh.nodes[0x10]["name"], "Own Name")
        self.assertEqual((mesh.nodes[0x11]["name"], mesh.nodes[0x11]["role"]), ("Calgary Hill", 11))
        self.assertNotIn(0x999, mesh.nodes)
        mesh.ingest("msh/CA/AB/2/e/LongFast/!0000beef", envelope(0x999, 3, data=data_msg(1, b"x"), hop_limit=1), NOW)
        self.assertEqual(mesh.nodes[0x999]["name"], "Elsewhere")  # named as soon as it is heard
        by = {n["name"]: n for n in m.snapshot(mesh, public_id, NOW)["nodes"]}
        self.assertEqual((by["Calgary Hill"]["mtRole"], by["Calgary Hill"]["mtGroup"]), ("ROUTER_LATE", "router"))

    def test_short_root_uses_position_then_gateway(self):
        mesh = m.Mesh()
        pos = sf(1, 510500000) + sf(2, -1140700000)
        mesh.ingest("msh/CA/2/e/LongFast/!0000beef", envelope(0xbeef, 1, encrypted=data_msg(m.PORT_POSITION, pos), gateway="!0000beef"), NOW)
        mesh.ingest("msh/CA/2/e/LongFast/!0000beef", envelope(0x60, 2, data=data_msg(1, b"x"), hop_limit=1), NOW)
        snap = m.snapshot(mesh, public_id, NOW)
        clusters = {n["name"]: n["cluster"] for n in snap["nodes"]}
        self.assertEqual(clusters["Meshtastic beef"], "Alberta")  # own position
        self.assertEqual(clusters["Meshtastic 0060"], "Alberta")  # via its gateway
        self.assertNotIn("51.05", str(mesh.dump()))  # no coordinates kept


class SnapshotTests(unittest.TestCase):
    def build(self):
        mesh = m.Mesh()
        mesh.ingest("msh/CA/AB/2/e/LongFast/!0000beef",
                    envelope(0x10, 1, encrypted=data_msg(m.PORT_NODEINFO, user(0x10, "YYC Router", "YR", role=2))), NOW)
        mesh.ingest("msh/CA/BC/2/e/LongFast/!0000cafe",
                    envelope(0x20, 2, encrypted=data_msg(m.PORT_NODEINFO, user(0x20, "Van Client", "VC"))), NOW - 3000)
        mesh.ingest("msh/CA/BC/2/e/LongFast/!0000cafe", envelope(0x21, 3, data=data_msg(1, b"hi")), NOW - 8 * m.DAY)
        return m.snapshot(mesh, public_id, NOW)

    def test_shape_roles_provinces_and_age(self):
        s = self.build()
        by = {n["name"]: n for n in s["nodes"]}
        self.assertEqual(by["YYC Router"]["role"], "repeater")
        self.assertEqual(by["YYC Router"]["cluster"], "Alberta")
        self.assertEqual(by["Van Client"]["role"], "companion")
        self.assertEqual(by["Van Client"]["cluster"], "British Columbia")
        self.assertEqual((by["YYC Router"]["mtRole"], by["YYC Router"]["mtGroup"]), ("ROUTER", "router"))
        self.assertEqual((by["Van Client"]["mtRole"], by["Van Client"]["mtGroup"]), ("CLIENT", "client"))
        self.assertEqual((by["Meshtastic beef"]["mtRole"], by["Meshtastic beef"]["mtGroup"]), (None, "unknown"))
        self.assertNotIn("Meshtastic 0021", by)  # older than 7 days
        self.assertTrue(by["Meshtastic beef"]["observer"])
        self.assertEqual(s["schema"], 2)
        for n in s["nodes"]:
            self.assertRegex(n["id"], r"^h_[a-f0-9]{16}$")

    def test_privacy(self):
        import json
        text = json.dumps(self.build())
        for bad in ["!00000010", "0000beef", "lat", "lon", "LongFast", "mqtt.mt.gt", "publicKey"]:
            self.assertNotIn(bad, text)

    def test_state_roundtrip(self):
        mesh = m.Mesh()
        mesh.ingest("msh/CA/AB/2/e/LongFast/!0000beef", envelope(0x10, 1, data=data_msg(1, b"x")), NOW)
        again = m.Mesh()
        again.load(__import__("json").loads(__import__("json").dumps(mesh.dump())))
        self.assertEqual(set(again.nodes), set(mesh.nodes))
        self.assertEqual(again.links, mesh.links)
        self.assertEqual(m.snapshot(again, public_id, NOW)["stats"]["totalPackets"], 1)  # count survives a restart

    def test_duplicate_copies_count_once(self):
        mesh = m.Mesh()
        for gw in ("!0000beef", "!0000cafe", "!0000beef"):
            mesh.ingest(f"msh/CA/AB/2/e/LongFast/{gw}", envelope(0x10, 42, data=data_msg(1, b"x"), gateway=gw), NOW)
        self.assertEqual(m.snapshot(mesh, public_id, NOW)["stats"]["totalPackets"], 1)


if __name__ == "__main__":
    unittest.main()
