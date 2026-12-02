"""Third relabel pass for Calgary Mesh (Meshtastic, YYC only, data via MeshDash).

Runs after brand_yyc.py and brand_canada.py: Canada wording becomes Calgary, and the
province islands become three role islands (YYC Routers / Clients / Others).
"""
from pathlib import Path
import sys

SITE = "https://bearclawyyc.meshmonitoring.com/"

YYC_ABOUT = (
    '<section><h3>YYC Mesh</h3><p>YYC Mesh is Calgary\'s custom Meshtastic mesh. It does not use the stock LongFast '
    'preset: radios run custom <strong>LongModTurbo</strong> settings, and the main channel is <strong>Custom</strong> '
    'instead of LongFast. More at <a href="https://yycmesh.com/">yycmesh.com</a> and '
    '<a href="https://yycmesh.com/about">yycmesh.com/about</a>.</p></section>'
    '<section><h3>Custom LongModTurbo settings</h3><p>Meshtastic app → Settings → LoRa:</p><ul>'
    '<li>Use Preset = <strong>OFF</strong></li><li>Bandwidth = <strong>500</strong></li>'
    '<li>Spread Factor = <strong>11</strong></li><li>Coding Rate = <strong>8</strong></li>'
    '<li>Frequency Override = <strong>902.6875 MHz</strong></li></ul>'
    '<p>The public channel uses the default Primary Channel 0 settings (<code>Key: AQ==</code>); '
    'the main channel is named <strong>Custom</strong> instead of LongFast.</p></section>'
)

INDEX = [
    ('<div class="about-grid">', '<div class="about-grid">' + YYC_ABOUT),
    ("<title>Canada Mesh | MeshMonitoring</title>", "<title>Calgary Mesh | MeshMonitoring</title>"),
    ("https://canadamesh.meshmonitoring.com/\" />", f"{SITE}\" />"),
    ('<strong>Canada Mesh</strong><span>Meshtastic · Krabs Lagoon by Canadaverse</span>',
     '<strong>Calgary Mesh</strong><span>Meshtastic · Krabs Lagoon by Canadaverse</span>'),
    ('<h1 id="lagoon-title">Canada Mesh</h1>', '<h1 id="lagoon-title">Calgary Mesh</h1>'),
    ("<p>Meshtastic · Canadaverse MQTT</p>", "<p>Meshtastic · YYC via MeshDash</p>"),
    ('https://github.com/wykweb/canadamesh">GitHub</a>', 'https://github.com/wykweb/yycmesh">GitHub</a>'),
    ('<a href="https://canadamesh.meshmonitoring.com/">Canada Mesh</a>',
     '<a href="https://canadamesh.meshmonitoring.com/">Canada Mesh</a><a href="https://bearclawyyc.meshmonitoring.com/">Calgary Mesh</a>'),
    ('<a href="https://ca.meshmonitoring.com/chat">Chat</a>', '<a href="https://yycmesh.meshmonitoring.com/chat">Chat</a>'),
    ('<a href="https://ca.meshmonitoring.com/map">Map</a>', '<a href="https://yycmesh.meshmonitoring.com/map">Map</a>'),
    ('<a href="https://ca.meshmonitoring.com/firehose">Packets</a>', '<a href="https://yycmesh.meshmonitoring.com/firehose">Packets</a>'),
    ('<a href="https://meshview2.meshmonitoring.com/">MeshView</a>',
     '<a href="https://yycmeshview.meshmonitoring.com/">YYC MeshView</a>'
     '<a href="https://yycmesh.com/">YYC Mesh (official)</a><a href="https://yycmesh.com/about">About YYC Mesh</a>'),
    ('content="Explore Canada\'s Meshtastic mesh from the Canadaverse MQTT, one island per province."',
     'content="Explore Calgary\'s (YYC) Meshtastic mesh by role and observed links."'),
    ('content="A cluster-first, accessible view of Canada\'s Meshtastic mesh."',
     'content="A cluster-first, accessible view of Calgary\'s Meshtastic mesh."'),
    ("Retrieving the latest Canada snapshot.", "Retrieving the latest YYC snapshot."),
    ("Observations come from the Canadaverse Meshtastic MQTT (public default channels only). Lagoon uses no local radio.",
     "YYC Mesh is Calgary's custom Meshtastic mesh (LongModTurbo, main channel Custom): "
     '<a href="https://yycmesh.com/">yycmesh.com</a>. Observations come from the YYC MQTT, read through MeshDash. '
     "Lagoon uses no local radio."),
    ("Canada-wide totals for the last 24 hours.", "YYC totals for the last 24 hours."),
    ("Canada Mesh puts each province on its own island, laid out roughly west to east: from the MQTT topic (msh/CA/AB → Alberta), else the node's position, else its gateway's province. Nodes with none of these sit on the Canada (msh/CA) island. It is not a geographic map.",
     "Calgary Mesh groups YYC nodes into neighbourhoods by Meshtastic role: routers, clients and other devices. It is not a geographic map."),
]

FILES = {
    "scripts/krabs-lagoon.js": [
        ("document.title = `Canada Mesh — ", "document.title = `Calgary Mesh — "),
        ("Waiting for the latest Canada snapshot.", "Waiting for the latest YYC snapshot."),
        ('"Canada snapshot", `Collected', '"YYC snapshot", `Collected'),
        ('"Empty Canada snapshot"', '"Empty YYC snapshot"'),
        ("No usable Canada snapshot has been received.", "No usable YYC snapshot has been received."),
        ("`The Canadaverse MQTT counted packets and active gateways over", "`The YYC MQTT counted packets and active gateways over"),
        ('["Activity source", "Canadaverse MQTT"]', '["Activity source", "YYC MQTT via MeshDash"]'),
        ('["Province", node.cluster]', '["Group", node.cluster]'),
    ],
    "scripts/krabs-lagoon/layout.js": [
        ('    const home = ({"Yukon": [150, 150]',
         '    const home = ({"YYC Clients": [690, 380], "YYC Routers": [250, 330], "YYC Others": [1010, 640]})[name] || ({"Yukon": [150, 150]'),
        ("    const island = Math.max(34, Math.min(100, 24 + Math.sqrt(members.length) * 6));\n",
         "    const island = /Clients$/.test(name) ? 118 : /Routers$/.test(name) ? 96 : /Others$/.test(name) ? 82\n"
         "      : Math.max(34, Math.min(100, 24 + Math.sqrt(members.length) * 6));\n"),
    ],
    "scripts/krabs-lagoon/renderer.js": [
        ('/Repeaters$/.test(cluster.id) ? "clusterLarge" : /Companions$/.test(cluster.id) ? "clusterMedium"',
         '/Repeaters$|Routers$/.test(cluster.id) ? "clusterLarge" : /Companions$|Clients$/.test(cluster.id) ? "clusterMedium"'),
        (': /Rooms$/.test(cluster.id) ? "clusterSmall"', ': /Rooms$|Others$/.test(cluster.id) ? "clusterSmall"'),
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
            print(f"brand_calgary: {file.name}: text not found, left as is: {m}")
        total += len(reps)
        done += len(reps) - len(missed)
    print(f"brand_calgary: {done}/{total} replacements applied")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/site/public/index.html")
