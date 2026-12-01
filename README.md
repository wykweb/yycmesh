# Calgary Mesh

**Live:** https://bearclawyyc.meshmonitoring.com

The Calgary (YYC) **Meshtastic** edition of the Krabs Lagoon, with the Bearspaw Den artwork. Its sister site
[Canada Mesh](https://canadamesh.meshmonitoring.com) ([repo](https://github.com/wykweb/canadamesh)) covers all of
Canada from the Canadaverse MQTT.

Built on **[Krabs Lagoon](https://github.com/n30nex/Krabs-Lagoon)** by **n30nex** / [Canadaverse](https://canadaverse.org/)
(used with permission), and on our editions [YYC Krabs Lagoon](https://github.com/wykweb/krabsyyc),
[Bearspaw Den Mesh](https://github.com/wykweb/bearspaw-den) and [Canada Mesh](https://github.com/wykweb/canadamesh).

## About YYC Mesh

[YYC Mesh](https://yycmesh.com/) ([about](https://yycmesh.com/about)) is Calgary's **custom Meshtastic mesh**. It does not
use the stock LongFast preset; radios run custom **LongModTurbo** settings and the main channel is **Custom** instead of
LongFast.

**Custom LongModTurbo settings** (Meshtastic app → Settings → LoRa):

| Setting | Value |
| --- | --- |
| Use Preset | OFF |
| Bandwidth | 500 |
| Spread Factor | 11 |
| Coding Rate | 8 |
| Frequency Override | 902.6875 MHz |

The public channel uses the default Primary Channel 0 settings (`Key: AQ==`); the main channel is named **Custom**
instead of LongFast. The same information is on the site's **About** tab.

## Where the data comes from

Calgary Mesh does **not** connect to any MQTT broker. Every minute `yyc_feeder.py` reads the state of
[MeshDash](https://meshdash.meshmonitoring.com/#traffic) over the VPS's internal Docker network and keeps only what [MeshDash](https://meshdash.meshmonitoring.com/#traffic)
heard on the **YYC** network (the same set as [MeshDash](https://meshdash.meshmonitoring.com/#traffic)'s "YYC" view; Custom is its main channel). The YYC broker's
address and login live only in [MeshDash](https://meshdash.meshmonitoring.com/#traffic)'s own deployment and appear nowhere in this repository.

- **Nodes:** every YYC node heard in the last 7 days, with name and Meshtastic role from [MeshDash](https://meshdash.meshmonitoring.com/#traffic).
- **Links:** [MeshDash](https://meshdash.meshmonitoring.com/#traffic)'s YYC links: direct RF receptions, traceroutes and NeighborInfo.
- **Gateways:** YYC nodes that uplink to MQTT (shown with the Gateway (MQTT) filter and in the inspector).
- **Totals:** packets and active gateways over the last 24 hours, YYC only.
- **Privacy:** node ids are salted hashes; no positions, node numbers, keys, message text or broker details are
  published.

## Islands

| Island | Meshtastic roles |
| --- | --- |
| YYC Routers (Bear Den) | ROUTER, ROUTER_LATE, ROUTER_CLIENT, REPEATER |
| YYC Clients (Crab Cove) | CLIENT, CLIENT_BASE, CLIENT_MUTE, CLIENT_HIDDEN |
| YYC Others (Cabin Isle) | TRACKER, TAK, TAK_TRACKER, LOST_AND_FOUND, SENSOR, or role not reported yet |

Only nodes heard on the **YYC** network are placed on the islands; nodes heard only on the Canadaverse MQTT are
left out (they appear on [Canada Mesh](https://canadamesh.meshmonitoring.com/) instead). A node that hasn't sent its
NodeInfo yet has no known role: it goes to YYC Others, unless it is an MQTT gateway, which goes to YYC Routers.
Click a node to see its exact Meshtastic role ("unknown" = no NodeInfo yet).

The left-hand **Roles** filters use Meshtastic roles (Router, Repeater, Client, Client mute, Tracker / TAK, Sensor,
Unknown, Gateway (MQTT)); hover a filter to see what it covers. The inspector shows the exact role.

## How the page is built

At start-up three relabel passes run over the pinned upstream page: `brand_yyc.py` (shared look and features:
Bearspaw art, neon links, 7-day view, header links), `brand_canada.py` (Meshtastic wording and role filters) and
`brand_calgary.py` (Calgary wording, role islands). `mt_feeder.py` is Canada Mesh's collector; here it only provides
the shared Meshtastic role tables.

