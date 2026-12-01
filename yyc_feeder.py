"""Calgary Mesh: YYC Meshtastic feeder for Krabs Lagoon.

Reads MeshDash's state over the VPS's internal Docker network and keeps only the
nodes and links MeshDash heard on the Calgary (YYC) broker. The broker itself is
never contacted from here, so its address appears nowhere in this project.

Islands are by Meshtastic role: YYC Routers, YYC Clients, YYC Others. Every minute
the Lagoon snapshot (schema 2) is written. No positions, keys, node IDs or message
text are published.
"""
import argparse
import json
import os
from pathlib import Path
import sys
import time
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mt_feeder import GROUP, ROLE, ROLE_NAMES, write_atomic  # noqa: E402  (shared Meshtastic role tables)

DAY = 86_400_000
NET = "YYC"
ISLANDS = {"repeater": "YYC Routers", "companion": "YYC Clients"}  # everything else -> YYC Others


def fetch_state(url, timeout=60, max_bytes=64_000_000):
    with urlopen(Request(url, headers={"Accept": "application/json", "User-Agent": "CalgaryMesh/1"}), timeout=timeout) as r:
        body = r.read(max_bytes + 1)
    if len(body) > max_bytes:
        raise ValueError("MeshDash state too large")
    return json.loads(body)


def build(state, public_id, now, max_age_days=7, net=NET):
    cutoff = now - max_age_days * DAY
    nodes, ids = [], {}
    for n in state.get("nodes", []):
        num, last = n.get("num"), n.get("last")
        if not isinstance(num, int) or net not in (n.get("nets") or []) or not isinstance(last, (int, float)) or last < cutoff:
            continue
        role_num = n.get("role") if isinstance(n.get("role"), int) else None
        role = ROLE.get(role_num, "other") if role_num is not None else ("repeater" if n.get("gw") else "other")
        name = " ".join(str(n.get("long") or "").split())[:100]
        if not name:
            short = str(n.get("short") or "").strip()
            name = f"Meshtastic {short}" if short else f"Meshtastic {num & 0xFFFF:04x}"
        rid = public_id(f"mt:{num:08x}")
        ids[num] = rid
        nodes.append({"id": rid, "name": name, "role": role, "observer": bool(n.get("gw")),
                      "cluster": ISLANDS.get(role, "YYC Others"), "lastSeen": int(last),
                      "mtRole": ROLE_NAMES.get(role_num, "UNKNOWN") if role_num is not None else None,
                      "mtGroup": GROUP.get(role_num, "unknown") if role_num is not None else "unknown"})
    links, seen = [], set()
    for l in state.get("links", []):
        a, b, t = l.get("a"), l.get("b"), l.get("t")
        if net not in (l.get("nets") or []) or a not in ids or b not in ids or a == b or not isinstance(t, (int, float)) or t < cutoff:
            continue
        key = tuple(sorted((ids[a], ids[b])))
        if key in seen:
            continue
        seen.add(key)
        links.append({"from": key[0], "to": key[1], "routes": 1, "lastSeen": int(t)})
    day_ago = now - DAY
    gateways = sum(1 for n in state.get("nodes", [])
                   if n.get("gw") and net in (n.get("nets") or []) and (n.get("gwLast") or n.get("last") or 0) >= day_ago)
    packets = sum(1 for e in state.get("events", [])
                  if isinstance(e, list) and len(e) >= 4 and e[3] == net and isinstance(e[0], (int, float)) and e[0] >= day_ago)
    nodes.sort(key=lambda n: n["id"])
    links.sort(key=lambda l: (l["from"], l["to"]))
    return {"schema": 2, "generatedAt": now, "nodes": nodes, "links": links,
            "stats": {"activeObservers": gateways, "totalPackets": packets, "windowHours": 24, "since": day_ago, "until": now},
            "coverage": {"directoryHasMore": False, "sampledRoutes": len(links), "sources": ["meshdash"]}}


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--source", default=os.environ.get("MESHDASH_URL"), required=not os.environ.get("MESHDASH_URL"),
                   help="MeshDash state URL (set by the deployment, not stored in this repo)")
    p.add_argument("--net", default=os.environ.get("MESH_NET", NET))
    p.add_argument("--upstream", default=os.environ.get("LAGOON_UPSTREAM", "/site"))
    p.add_argument("--output", type=Path, default=Path(os.environ.get("LAGOON_OUTPUT", "/site/public/data/snapshot.json")))
    p.add_argument("--every", type=int, default=60)
    p.add_argument("--max-age-days", type=int, default=7)
    a = p.parse_args()
    sys.path.insert(0, str(Path(a.upstream).resolve()))
    from snapshot import public_id  # upstream Krabs Lagoon id hashing
    last = None
    while True:
        started = time.time()
        try:
            snap = build(fetch_state(a.source), public_id, int(time.time() * 1000), a.max_age_days, a.net)
            write_atomic(snap, a.output)
            summary = (len(snap["nodes"]), len(snap["links"]))
            if summary != last:
                groups = {}
                for n in snap["nodes"]:
                    groups[n["cluster"]] = groups.get(n["cluster"], 0) + 1
                print(f"published {summary[0]} {a.net} nodes, {summary[1]} links; {json.dumps(groups)}", flush=True)
                last = summary
        except Exception as exc:  # MeshDash busy or restarting: the previous snapshot stays
            print(f"rebuild failed: {type(exc).__name__}: {exc}", flush=True)
        time.sleep(max(5, a.every - (time.time() - started)))


if __name__ == "__main__":
    main()
