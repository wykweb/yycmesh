"""Canada Mesh: Meshtastic feeder for Krabs Lagoon.

Listens (read-only) to a Meshtastic MQTT broker - by default Canadaverse,
topic msh/CA/# - decodes the protobuf traffic and keeps a rolling 7-day picture:

* nodes        every node heard; name and role from NodeInfo / MapReport
* gateways     nodes that uplink to MQTT (shown as observers)
* links        0-hop receptions (node -> gateway), NeighborInfo, traceroutes
* provinces    from the MQTT topic (msh/CA/AB/... -> Alberta); one island each

Every minute it writes the Lagoon's snapshot (schema 2). Only the public default
key is used to decrypt; packets on private channels count as "heard" and nothing
else. No positions, keys or message text are stored or published.
"""
import argparse
import base64
import json
import os
from pathlib import Path
import struct
import sys
import threading
import time

DAY = 86_400_000
DEFAULT_PSK = base64.b64decode("1PG7OiApB1nwvP+rz05pAQ==")
BROADCAST = 0xFFFFFFFF
PROVINCES = {
    "AB": "Alberta", "BC": "British Columbia", "SK": "Saskatchewan", "MB": "Manitoba",
    "ON": "Ontario", "QC": "Quebec", "NB": "New Brunswick", "NS": "Nova Scotia",
    "PE": "PEI", "NL": "Newfoundland", "YT": "Yukon", "NT": "NWT", "NU": "Nunavut",
}
# Meshtastic Config.DeviceConfig.Role -> Lagoon role
ROLE = {0: "companion", 1: "companion", 2: "repeater", 3: "repeater", 4: "repeater", 5: "other",
        6: "other", 7: "other", 8: "companion", 9: "other", 10: "other", 11: "repeater", 12: "companion"}
ROLE_NAMES = {0: "CLIENT", 1: "CLIENT_MUTE", 2: "ROUTER", 3: "ROUTER_CLIENT", 4: "REPEATER", 5: "TRACKER", 6: "SENSOR",
              7: "TAK", 8: "CLIENT_HIDDEN", 9: "LOST_AND_FOUND", 10: "TAK_TRACKER", 11: "ROUTER_LATE", 12: "CLIENT_BASE"}
# Meshtastic role -> filter group shown on the page
GROUP = {0: "client", 12: "client", 1: "client_mute", 8: "client_mute", 2: "router", 3: "router", 11: "router",
         4: "repeater", 5: "tracker", 7: "tracker", 9: "tracker", 10: "tracker", 6: "sensor"}
GENERIC = "Canada (msh/CA)"  # nodes whose topic, position and gateway give no province
PORT_POSITION, PORT_NODEINFO, PORT_TRACEROUTE, PORT_NEIGHBORINFO, PORT_MAPREPORT = 3, 4, 70, 71, 73


# ------------------------------------------------------------ protobuf (wire format)
def _varint(buf, i):
    shift = result = 0
    while True:
        if i >= len(buf):
            raise ValueError("truncated varint")
        b = buf[i]
        i += 1
        result |= (b & 0x7F) << shift
        if not b & 0x80:
            return result, i
        shift += 7
        if shift > 70:
            raise ValueError("varint too long")


def fields(buf):
    """Parse one protobuf message into {field_number: [values]} (bytes for length-delimited)."""
    out, i = {}, 0
    while i < len(buf):
        key, i = _varint(buf, i)
        num, wt = key >> 3, key & 7
        if wt == 0:
            val, i = _varint(buf, i)
        elif wt == 1:
            val, i = buf[i:i + 8], i + 8
        elif wt == 2:
            n, i = _varint(buf, i)
            val, i = buf[i:i + n], i + n
        elif wt == 5:
            val, i = buf[i:i + 4], i + 4
        else:
            raise ValueError("unsupported wire type")
        if i > len(buf) or num == 0:
            raise ValueError("truncated message")
        out.setdefault(num, []).append(val)
    return out


def u32(v):
    return struct.unpack("<I", v)[0] if isinstance(v, (bytes, bytearray)) and len(v) == 4 else int(v or 0)


def first(f, n, default=None):
    v = f.get(n)
    return v[0] if v else default


def text(v):
    try:
        return bytes(v).decode("utf-8", "replace") if v is not None else None
    except Exception:
        return None


def packed_u32(values, fixed=True):
    """Repeated fixed32 (packed or not) -> list of ints."""
    out = []
    for v in values or []:
        if isinstance(v, (bytes, bytearray)) and fixed:
            out += [struct.unpack_from("<I", v, k)[0] for k in range(0, len(v) - len(v) % 4, 4)] if len(v) != 4 else [u32(v)]
        else:
            out.append(int(v))
    return out


def decrypt(packet_id, sender, data, key=DEFAULT_PSK):
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    nonce = struct.pack("<QI", packet_id, sender) + b"\0\0\0\0"
    d = Cipher(algorithms.AES(key), modes.CTR(nonce)).decryptor()
    return d.update(data) + d.finalize()


def decode_envelope(payload):
    """ServiceEnvelope bytes -> dict with the parts the Lagoon uses (or None)."""
    env = fields(payload)
    pkt_raw = first(env, 1)
    if pkt_raw is None:
        return None
    p = fields(pkt_raw)
    out = {
        "from": u32(first(p, 1)), "to": u32(first(p, 2)), "id": u32(first(p, 6)),
        "hop_limit": first(p, 9, 0), "hop_start": first(p, 15, 0),
        "gateway": text(first(env, 3)), "channel": text(first(env, 2)),
        "port": None, "payload": None, "request_id": None, "decrypted": False,
    }
    data_raw = first(p, 4)
    if data_raw is None and first(p, 5) is not None and out["from"]:
        try:
            plain = decrypt(out["id"], out["from"], bytes(first(p, 5)))
            d = fields(plain)
            port = first(d, 1)
            if isinstance(port, int) and 0 < port < 512:
                data_raw, out["decrypted"] = plain, True
        except Exception:
            data_raw = None
    if data_raw is not None:
        try:
            d = fields(data_raw)
            out["port"] = first(d, 1)
            out["payload"] = first(d, 2, b"")
            rid = first(d, 6)
            out["request_id"] = u32(rid) if rid is not None else None
        except ValueError:
            pass
    return out


def node_num(text_id):
    """'!a1b2c3d4' -> int."""
    if isinstance(text_id, str) and len(text_id) == 9 and text_id[0] == "!":
        try:
            return int(text_id[1:], 16)
        except ValueError:
            return None
    return None


def province_of(topic):
    parts = topic.split("/")
    if len(parts) > 2 and parts[0] == "msh" and parts[1] == "CA":
        code = parts[2].upper()
        if code in PROVINCES:
            return PROVINCES[code]
    return GENERIC


def province_at(lat, lon):
    """Rough province from a position (only used to pick an island; never published)."""
    if not (41 <= lat <= 84 and -141 <= lon <= -52):
        return None
    if lat >= 60:
        return "Yukon" if lon < -124 else "NWT" if lon < -102 else "Nunavut" if lon < -64 else "Quebec"
    if lon < -120:
        return "British Columbia"
    if lon < -110:
        return "Alberta"
    if lon < -101.5:
        return "Saskatchewan"
    if lon < -95.1:
        return "Manitoba"
    if lon < -79.5:
        return "Ontario"
    if lon < -74.5:
        return "Ontario" if lat < 46 else "Quebec"
    if lon < -66.9 and lat > 47.3 or lon < -69:
        return "Quebec"
    if lon > -60 or (lat > 51.5 and lon > -67):
        return "Newfoundland"
    if 45.9 <= lat <= 47.1 and -64.5 <= lon <= -61.9:
        return "PEI"
    if lon > -64.4 and lat < 46.1 or lon > -61.9:
        return "Nova Scotia"
    return "New Brunswick"


def sfixed(v):
    return struct.unpack("<i", v)[0] if isinstance(v, (bytes, bytearray)) and len(v) == 4 else None


# ------------------------------------------------------------ rolling state
class Mesh:
    def __init__(self):
        self.nodes = {}     # num -> {name, short, role, gw, last, prov: {name: last}}
        self.links = {}     # "a-b" -> [hits, last]
        self.packets = {}   # "from:id" -> ms first heard (24 h, de-duplicated)
        self.roots = {}     # topic root -> message count (diagnostics)
        self.minutes = {}   # minute -> unique packets first heard then (24 h; saved with the state)
        self.seed = {}      # num -> (long, short, role) from another collector, used only until a node names itself
        self.lock = threading.Lock()

    def _node(self, num, now):
        n = self.nodes.setdefault(num, {"name": None, "short": None, "role": None, "gw": False, "last": now, "prov": {}})
        n.setdefault("pos", None)
        n.setdefault("via", None)
        self._fill(num, n)
        n["last"] = max(n["last"], now)
        return n

    def _link(self, a, b, now):
        if not a or not b or a == b or BROADCAST in (a, b):
            return
        key = f"{min(a, b)}-{max(a, b)}"
        hit = self.links.setdefault(key, [0, now])
        hit[0] += 1
        hit[1] = max(hit[1], now)

    def ingest(self, topic, payload, now):
        if "/json/" in topic or "/stat/" in topic:
            return
        try:
            pkt = decode_envelope(payload)
        except ValueError:
            return
        if not pkt or not pkt["from"] or pkt["from"] == BROADCAST:
            return
        prov = province_of(topic)
        root = "/".join(topic.split("/")[:3])
        with self.lock:
            self.roots[root] = self.roots.get(root, 0) + 1
            src = self._node(pkt["from"], now)
            src["prov"][prov] = now
            gw = node_num(pkt["gateway"])
            if gw and gw != pkt["from"]:
                src["via"] = gw
            if gw:
                g = self._node(gw, now)
                g["gw"] = True
                g["prov"][prov] = now
                if pkt["hop_start"] and pkt["hop_limit"] == pkt["hop_start"] and gw != pkt["from"]:
                    self._link(pkt["from"], gw, now)  # heard directly, no hops
            if pkt["id"]:
                key = f"{pkt['from']}:{pkt['id']}"
                if key not in self.packets:
                    self.packets[key] = now
                    minute = now // 60_000
                    self.minutes[minute] = self.minutes.get(minute, 0) + 1
            self._payload(pkt, src, now)

    def _payload(self, pkt, src, now):
        port, body = pkt["port"], pkt["payload"]
        if body is None:
            return
        try:
            if port == PORT_NODEINFO:
                u = fields(body)
                if node_num(text(first(u, 1))) != pkt["from"]:
                    return  # User.id must match the sender, else it's noise
                src["name"] = text(first(u, 2)) or src["name"]
                src["short"] = text(first(u, 3)) or src["short"]
                src["role"] = first(u, 7, 0)
            elif port == PORT_MAPREPORT:
                m = fields(body)
                src["name"] = text(first(m, 1)) or src["name"]
                src["short"] = text(first(m, 2)) or src["short"]
                src["role"] = first(m, 3, 0)
                self._position(src, first(m, 9), first(m, 10))
            elif port == PORT_POSITION:
                pos = fields(body)
                self._position(src, first(pos, 1), first(pos, 2))
            elif port == PORT_NEIGHBORINFO:
                ni = fields(body)
                me = first(ni, 1)
                if me != pkt["from"] or len(ni.get(4, [])) > 64:
                    return
                for raw in ni.get(4, []):
                    other = first(fields(raw), 1)
                    if other:
                        self._node(other, now)
                        self._link(me, other, now)
            elif port == PORT_TRACEROUTE and pkt["request_id"]:
                r = fields(body)
                if len(packed_u32(r.get(1))) > 8 or len(packed_u32(r.get(3))) > 8:
                    return
                for chain in ([pkt["to"], *packed_u32(r.get(1)), pkt["from"]],
                              [pkt["from"], *packed_u32(r.get(3)), pkt["to"]] if r.get(3) else []):
                    hops = [h for h in chain if h and h != BROADCAST]
                    for a, b in zip(hops, hops[1:]):
                        self._node(a, now)
                        self._node(b, now)
                        self._link(a, b, now)
        except ValueError:
            pass

    def _fill(self, num, n):
        seed = self.seed.get(num)
        if seed:
            n["name"] = n["name"] or seed[0]
            n["short"] = n["short"] or seed[1]
            if n["role"] is None and seed[2] is not None:
                n["role"] = seed[2]

    def apply_seed(self, seed):
        """seed: {num: (long, short, role)}; fills only nodes that have not named themselves."""
        with self.lock:
            self.seed = seed
            for num, n in self.nodes.items():
                self._fill(num, n)

    @staticmethod
    def _position(node, lat_raw, lon_raw):
        lat, lon = sfixed(lat_raw), sfixed(lon_raw)
        if lat is None or lon is None or (lat == 0 and lon == 0):
            return
        place = province_at(lat / 1e7, lon / 1e7)
        if place:
            node["pos"] = place  # only the province is kept, never coordinates

    def prune(self, now, keep_days):
        cutoff = now - keep_days * DAY
        with self.lock:
            self.nodes = {k: v for k, v in self.nodes.items() if v["last"] >= cutoff}
            self.links = {k: v for k, v in self.links.items() if v[1] >= cutoff}
            self.packets = {k: v for k, v in self.packets.items() if v >= now - DAY}
            self.minutes = {k: v for k, v in self.minutes.items() if k * 60_000 >= now - DAY}

    def dump(self):
        with self.lock:
            return {"nodes": {str(k): v for k, v in self.nodes.items()}, "links": self.links,
                    "minutes": {str(k): v for k, v in self.minutes.items()}}

    def load(self, data):
        self.nodes = {int(k): v for k, v in data.get("nodes", {}).items()}
        self.links = {k: list(v) for k, v in data.get("links", {}).items()}
        self.minutes = {int(k): v for k, v in data.get("minutes", {}).items()}


# ------------------------------------------------------------ snapshot
def display_name(num, n):
    name = " ".join((n.get("name") or "").split())[:100]
    return name or (f"Meshtastic {n['short']}" if n.get("short") else f"Meshtastic {num & 0xFFFF:04x}")


def province(num, n, nodes, depth=0):
    """Topic province first, then the node's own position, then its gateway's province."""
    named = {k: v for k, v in n["prov"].items() if k not in (GENERIC, "Canada")}
    if named:
        return max(named.items(), key=lambda kv: kv[1])[0]
    if n.get("pos"):
        return n["pos"]
    via = n.get("via")
    if via and depth == 0 and via in nodes:
        return province(via, nodes[via], nodes, 1)
    return GENERIC


def snapshot(mesh, public_id, now, max_age_days=7):
    with mesh.lock:
        nodes, ids = [], {}
        for num, n in mesh.nodes.items():
            if now - n["last"] > max_age_days * DAY:
                continue
            rid = public_id(f"mt:{num:08x}")
            ids[num] = rid
            prov = province(num, n, mesh.nodes)
            role = ROLE.get(n["role"], "other") if n["role"] is not None else ("repeater" if n["gw"] else "other")
            known = n["role"] is not None
            nodes.append({"id": rid, "name": display_name(num, n), "role": role, "observer": bool(n["gw"]),
                          "cluster": prov, "lastSeen": n["last"],
                          "mtRole": ROLE_NAMES.get(n["role"], "UNKNOWN") if known else None,
                          "mtGroup": GROUP.get(n["role"], "unknown") if known else "unknown"})
        links = []
        for key, (hits, last) in mesh.links.items():
            a, b = (int(x) for x in key.split("-"))
            if a in ids and b in ids and now - last <= max_age_days * DAY:
                links.append({"from": ids[a], "to": ids[b], "routes": max(1, hits), "lastSeen": last})
        day_ago = now - DAY
        gateways = sum(1 for n in mesh.nodes.values() if n["gw"] and n["last"] >= day_ago)
        packets = sum(v for k, v in mesh.minutes.items() if k * 60_000 >= day_ago)
    nodes.sort(key=lambda n: n["id"])
    links.sort(key=lambda l: (l["from"], l["to"]))
    return {"schema": 2, "generatedAt": now, "nodes": nodes, "links": links,
            "stats": {"activeObservers": gateways, "totalPackets": packets, "windowHours": 24,
                      "since": day_ago, "until": now},
            "coverage": {"directoryHasMore": False, "sampledRoutes": len(links), "sources": ["mqtt"]}}


def load_seed(url, timeout=60, max_bytes=64_000_000):
    """Names and roles from MeshDash's /api/state (nodes: num, long, short, role)."""
    from urllib.request import Request, urlopen
    with urlopen(Request(url, headers={"Accept": "application/json", "User-Agent": "CanadaMesh/1"}), timeout=timeout) as r:
        body = r.read(max_bytes + 1)
    if len(body) > max_bytes:
        raise ValueError("seed too large")
    seed = {}
    for n in json.loads(body).get("nodes", []):
        num, long_name = n.get("num"), n.get("long")
        if isinstance(num, int) and isinstance(long_name, str) and long_name.strip():
            role = n.get("role") if isinstance(n.get("role"), int) else None
            seed[num] = (long_name.strip()[:100], (n.get("short") or "")[:8] or None, role)
    return seed


def write_atomic(data, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.chmod(0o644)
    os.replace(tmp, path)


# ------------------------------------------------------------ main loop
def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--host", default=os.environ.get("MQTT_HOST", "mqtt.mt.gt"))
    p.add_argument("--port", type=int, default=int(os.environ.get("MQTT_PORT", "1883")))
    p.add_argument("--topic", default=os.environ.get("MQTT_TOPIC", "msh/CA/#"))
    p.add_argument("--upstream", default=os.environ.get("LAGOON_UPSTREAM", "/site"))
    p.add_argument("--output", type=Path, default=Path(os.environ.get("LAGOON_OUTPUT", "/site/public/data/snapshot.json")))
    p.add_argument("--state", type=Path, default=Path(os.environ.get("MESH_STATE", "/data/mesh-state.json")))
    p.add_argument("--every", type=int, default=60)
    p.add_argument("--seed-url", default=os.environ.get("NAME_SEED_URL", ""),
                   help="optional MeshDash /api/state URL used to name nodes that have not sent NodeInfo yet")
    p.add_argument("--max-age-days", type=int, default=7)
    a = p.parse_args()

    sys.path.insert(0, str(Path(a.upstream).resolve()))
    from snapshot import public_id  # upstream Krabs Lagoon id hashing
    import paho.mqtt.client as mqtt

    mesh = Mesh()
    if a.state.is_file():
        try:
            mesh.load(json.loads(a.state.read_text()))
            print(f"restored {len(mesh.nodes)} nodes, {len(mesh.links)} links", flush=True)
        except Exception as exc:
            print(f"state not restored: {exc}", flush=True)

    counts = {"msgs": 0}

    def on_connect(client, userdata, flags, reason, props=None):
        print(f"connected to {a.host}: {reason}; subscribing {a.topic}", flush=True)
        client.subscribe(a.topic, qos=0)

    def on_message(client, userdata, msg):
        counts["msgs"] += 1
        mesh.ingest(msg.topic, msg.payload, int(time.time() * 1000))

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"canadamesh-{os.getpid()}")
    if os.environ.get("MQTT_USER"):
        client.username_pw_set(os.environ["MQTT_USER"], os.environ.get("MQTT_PASS", ""))
    client.on_connect, client.on_message = on_connect, on_message
    client.reconnect_delay_set(5, 120)
    client.connect_async(a.host, a.port, keepalive=60)
    client.loop_start()

    def seed_loop():
        while a.seed_url:
            try:
                seed = load_seed(a.seed_url)
                mesh.apply_seed(seed)
                print(f"name seed: {len(seed)} named nodes available", flush=True)
            except Exception as exc:
                print(f"name seed failed: {type(exc).__name__}: {exc}", flush=True)
            time.sleep(30 * 60)

    threading.Thread(target=seed_loop, daemon=True).start()

    last_save = 0
    last_roots = int(time.time() * 1000)
    while True:
        time.sleep(a.every)
        now = int(time.time() * 1000)
        mesh.prune(now, a.max_age_days)
        snap = snapshot(mesh, public_id, now, a.max_age_days)
        write_atomic(snap, a.output)
        provinces = {}
        for n in snap["nodes"]:
            provinces[n["cluster"]] = provinces.get(n["cluster"], 0) + 1
        print(f"{counts['msgs']} msgs; published {len(snap['nodes'])} nodes, {len(snap['links'])} links; "
              f"{json.dumps(provinces, ensure_ascii=False)}", flush=True)
        counts["msgs"] = 0
        if now - last_roots >= 10 * 60_000:
            with mesh.lock:
                top = sorted(mesh.roots.items(), key=lambda kv: -kv[1])[:12]
                mesh.roots.clear()
            print("topic roots (10 min): " + ", ".join(f"{k}={v}" for k, v in top), flush=True)
            last_roots = now
        if now - last_save >= 5 * 60_000:
            write_atomic(mesh.dump(), a.state)
            last_save = now


if __name__ == "__main__":
    main()
