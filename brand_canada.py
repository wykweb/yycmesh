"""Second relabel pass for Canada Mesh (Meshtastic, Canada-wide).

Runs after brand_yyc.py (which gives the Bearspaw look and shared features) and
turns its YYC / MeshCore wording into Meshtastic wording, and its role islands
into one island per province placed roughly west to east like a map of Canada.
Each replacement is skipped with a note if the text is not found.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from brand_yyc import _key  # noqa: E402  (same colour-key markup as the first pass)

SITE = "https://canadamesh.meshmonitoring.com/"
# (filter value, label, Meshtastic roles it covers)
MT_FILTERS = [
    ("router", "Router", "ROUTER, ROUTER_LATE, ROUTER_CLIENT"),
    ("repeater", "Repeater", "REPEATER"),
    ("client", "Client", "CLIENT, CLIENT_BASE"),
    ("client_mute", "Client mute", "CLIENT_MUTE, CLIENT_HIDDEN"),
    ("tracker", "Tracker / TAK", "TRACKER, TAK, TAK_TRACKER, LOST_AND_FOUND"),
    ("sensor", "Sensor", "SENSOR"),
    ("unknown", "Unknown", "No NodeInfo received yet"),
    ("observer", "Gateway (MQTT)", "Any node uplinking to MQTT"),
]
MT_JS = ("const MT_GROUPS = " + repr([[v, l] for v, l, _ in MT_FILTERS]).replace("'", '"') + ";\n"
         "const MT_LABEL = Object.fromEntries(MT_GROUPS);\n")
LABEL = "(MT_LABEL[node.mtGroup] || node.role)"

INDEX = [
    ("<title>Bearspaw Den Mesh | MeshMonitoring</title>", "<title>Canada Mesh | MeshMonitoring</title>"),
    ("https://bearspaw.meshmonitoring.com/\" />", f"{SITE}\" />"),
    ('<strong>Bearspaw Den Mesh</strong><span>Krabs Lagoon by Canadaverse</span>',
     '<strong>Canada Mesh</strong><span>Meshtastic · Krabs Lagoon by Canadaverse</span>'),
    ('<h1 id="lagoon-title">Bearspaw Den Mesh</h1>', '<h1 id="lagoon-title">Canada Mesh</h1>'),
    ("<p>YYC MeshCore · CoreScope + Beacon</p>", "<p>Meshtastic · Canadaverse MQTT</p>"),
    ('https://github.com/wykweb/bearspaw-den">GitHub</a>', 'https://github.com/wykweb/canadamesh">GitHub</a>'),
    ('<a href="https://bearspaw.meshmonitoring.com/">Bearspaw Den Mesh</a>',
     '<a href="https://bearspaw.meshmonitoring.com/">Bearspaw Den Mesh</a><a href="https://canadamesh.meshmonitoring.com/">Canada Mesh</a>'),
    ('<a href="https://albertamesh.ca/">Home</a>', '<a href="https://ca.meshmonitoring.com/chat">Chat</a>'),
    ('<a href="https://cartoyyc.meshmonitoring.com/">Map</a>', '<a href="https://ca.meshmonitoring.com/map">Map</a>'),
    ('<a href="https://corescopeyyc.meshmonitoring.com/#/packets">Packets</a>', '<a href="https://ca.meshmonitoring.com/firehose">Packets</a>'),
    ('<a href="https://cartoyyc.meshmonitoring.com/">YYC Map</a><a href="https://corescopeyyc.meshmonitoring.com/#/packets">YYC Packets</a>',
     '<a href="https://meshdash.meshmonitoring.com/">MeshDash</a><a href="https://meshview2.meshmonitoring.com/">MeshView</a>'),
    ('content="Explore the current YYC (Calgary) MeshCore snapshot by role and observed route links."',
     'content="Explore Canada\'s Meshtastic mesh from the Canadaverse MQTT, one island per province."'),
    ('content="A cluster-first, accessible view of the current YYC MeshCore snapshot."',
     'content="A cluster-first, accessible view of Canada\'s Meshtastic mesh."'),
    ("Retrieving the latest YYC snapshot.", "Retrieving the latest Canada snapshot."),
    ("YYC observations come from CoreScope (local MeshCore observers) and MeshCore Canada's Beacon. Lagoon uses no local radio.",
     "Observations come from the Canadaverse Meshtastic MQTT (public default channels only). Lagoon uses no local radio."),
    ("YYC totals for the last 24 hours.", "Canada-wide totals for the last 24 hours."),
    ("This YYC Lagoon groups Calgary-area nodes into neighbourhoods by role: repeaters, rooms and companions. It is not a geographic map.",
     "Canada Mesh puts each province on its own island, laid out roughly west to east: from the MQTT topic (msh/CA/AB → Alberta), else the node's position, else its gateway's province. Nodes with none of these sit on the Canada (msh/CA) island. It is not a geographic map."),
    ("Lines represent neighbours identified by CoreScope and consecutive hops identified by Beacon.",
     "Lines come from direct receptions by MQTT gateways, NeighborInfo reports and traceroutes."),
    # Role filters: Meshtastic roles instead of MeshCore's
    ("""              <label><input type="checkbox" name="role" value="repeater" /><span>Repeater</span></label>
              <label><input type="checkbox" name="role" value="companion" /><span>Companion</span></label>
              <label><input type="checkbox" name="role" value="observer" /><span>Observer</span></label>
              <label><input type="checkbox" name="role" value="room" /><span>Room</span></label>
              <label><input type="checkbox" name="role" value="other" /><span>Other</span></label>""",
     "\n".join(f'              <label title="{tip}"><input type="checkbox" name="role" value="{value}" /><span>{label}</span></label>'
               for value, label, tip in MT_FILTERS)),
    # metric labels: Meshtastic has MQTT gateways, not observers
    ("<div><dt>Active observers</dt><dd id=\"metric-network\">", "<div><dt>Active gateways</dt><dd id=\"metric-network\">"),
    ("<div><dt>Network packets</dt><dd id=\"activity-observer\">Unknown</dd></div><div><dt>Active observers</dt>",
     "<div><dt>Packets (24 h)</dt><dd id=\"activity-observer\">Unknown</dd></div><div><dt>Active gateways</dt>"),
    # neon colour key
    (">Repeater ↔ repeater</span>", ">Router ↔ router</span>"),
    (">Companion ↔ repeater</span>", ">Client ↔ router</span>"),
    (">Companion ↔ companion / room</span>", ">Client ↔ client</span>"),
    # Meshtastic has no rooms: drop those two key entries
    (_key("#c04dff", "Room ↔ repeater"), ""),
    (_key("#ff3df2", "Room ↔ room"), ""),
]

FILES = {
    "scripts/krabs-lagoon.js": [
        ("document.title = `Bearspaw Den Mesh — ", "document.title = `Canada Mesh — "),
        ("Waiting for the latest YYC snapshot.", "Waiting for the latest Canada snapshot."),
        ('"YYC snapshot", `Collected', '"Canada snapshot", `Collected'),
        ('"Empty YYC snapshot"', '"Empty Canada snapshot"'),
        ("No usable YYC snapshot has been received.", "No usable Canada snapshot has been received."),
        ("`CoreScope and Beacon counted YYC packets and active observers over", "`The Canadaverse MQTT counted packets and active gateways over"),
        ('["Activity source", "CoreScope + Beacon"]', '["Activity source", "Canadaverse MQTT"]'),
        ('["Observer region", node.cluster]', '["Province", node.cluster]'),
        ('["Observer facet", node.observer ? "Yes" : "No"]', '["MQTT gateway", node.observer ? "Yes" : "No"]'),
        # Meshtastic role groups: filters, counts and every place the page prints a role
        ('import { LagoonRenderer } from "./krabs-lagoon/renderer.js";\n',
         'import { LagoonRenderer } from "./krabs-lagoon/renderer.js";\n' + MT_JS),
        ('["repeater", "companion", "observer", "room", "other"].map((role) => [role, state.visibleNodes.filter((node) => node.role === role || (role === "observer" && node.observer)).length])',
         'MT_GROUPS.map(([role]) => [role, state.visibleNodes.filter((node) => node.mtGroup === role || (role === "observer" && node.observer)).length])'),
        ("label.textContent = role[0].toUpperCase() + role.slice(1);", "label.textContent = MT_LABEL[role] || role;"),
        ("roles.has(node.role) || (node.observer", "roles.has(node.mtGroup) || (node.observer"),
        ("`${node.role[0].toUpperCase() + node.role.slice(1)} in the current public snapshot.`",
         f"`${{{LABEL}}} in the current public snapshot.`"),
        ("${node.name}, ${node.role}, ", f"${{node.name}}, ${{{LABEL}}}, "),
        ("`${node.role} · ${node.status}", f"`${{{LABEL}}} · ${{node.status}}"),
        ("`${node.name} — ${node.role}, ", f"`${{node.name}} — ${{{LABEL}}}, "),
        ("`${node.name} ${node.cluster} ${node.role} ${status}`",
         f"`${{node.name}} ${{node.cluster}} ${{node.role}} ${{{LABEL}}} ${{node.mtRole || \"\"}} ${{status}}`"),
        ("`Sample: ${state.snapshot.nodes.length.toLocaleString()} recent directory entries and ${coverage.sampledRoutes} recorded routes. Lines join consecutive identified hops.`",
         "`${state.snapshot.nodes.length.toLocaleString()} Meshtastic nodes heard in the last 7 days and ${coverage.sampledRoutes} links. Lines come from direct receptions, NeighborInfo and traceroutes.`"),
        ('"Links come from resolved adjacent hops in the route sample; signal strength is not reported."',
         '"Links come from direct receptions by MQTT gateways, NeighborInfo reports and traceroutes; signal strength is not shown."'),
        ('"No resolved adjacent hops for this node in the sampled routes."',
         '"No links for this node yet: it has not been heard directly by a gateway, in NeighborInfo or in a traceroute."'),
        ('["Province", node.cluster]', '["Meshtastic role", node.mtRole || "Not reported yet"], ["Province", node.cluster]'),
    ],
    # Province islands: size from node count, homes placed west to east.
    "scripts/krabs-lagoon/url-state.js": [
        ('const ROLES = new Set(["repeater", "companion", "observer", "room", "other"]);',
         "const ROLES = new Set(" + repr([v for v, _, _ in MT_FILTERS]).replace("'", '"') + ");"),
    ],
    "scripts/krabs-lagoon/layout.js": [
        ("    const home = /Repeaters$/.test(name) ? [720, 330] : /Companions$/.test(name) ? [265, 400] : /Rooms$/.test(name) ? [1000, 640] : null;\n",
         "    const home = ({\"Yukon\": [150, 150], \"NWT\": [330, 130], \"Nunavut\": [560, 120],\n"
         "      \"British Columbia\": [150, 420], \"Alberta\": [360, 430], \"Saskatchewan\": [550, 470], \"Manitoba\": [700, 390],\n"
         "      \"Ontario\": [790, 600], \"Quebec\": [960, 400], \"New Brunswick\": [1060, 590], \"PEI\": [1150, 520],\n"
         "      \"Nova Scotia\": [1140, 680], \"Newfoundland\": [1130, 250], \"Canada (msh/CA)\": [560, 700]})[name] || null;\n"),
        ("    const island = /Repeaters$/.test(name) ? 120 : /Companions$/.test(name) ? 108 : /Rooms$/.test(name) ? 80 : 0;\n",
         "    const island = Math.max(34, Math.min(100, 24 + Math.sqrt(members.length) * 6));\n"),
        ("    const clusterRadius = island ? innerRadius + Math.max(40, Math.min(120, Math.sqrt(members.length) * 14))\n",
         "    const clusterRadius = island ? innerRadius + Math.max(26, Math.min(110, Math.sqrt(members.length) * 9))\n"),
    ],
}


def patch(text, reps):
    missed = []
    for old, new in reps:
        if old in text:
            text = text.replace(old, new)
        else:
            missed.append(old[:70])
    return text, missed


def main(index_path):
    index = Path(index_path)
    public = index.parent
    total = done = 0
    for file, reps in [(index, INDEX)] + [(public / rel, reps) for rel, reps in FILES.items()]:
        text, missed = patch(file.read_text(encoding="utf-8"), reps)
        file.write_text(text, encoding="utf-8")
        for m in missed:
            print(f"brand_canada: {file.name}: text not found, left as is: {m}")
        total += len(reps)
        done += len(reps) - len(missed)
    print(f"brand_canada: {done}/{total} replacements applied")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/site/public/index.html")
