"""Pack the Bearspaw Den artwork into the Lagoon's art files.

Input  (art-src/):  bg-lagoon.png, island-repeaters.png, island-companions.png,
                    island-rooms.png, node-repeater.png, node-companion.png,
                    node-room.png, node-other.png
Output (overlay/art/): background in three sizes (WebP + AVIF), a new sprite sheet
                    and runtime-manifest.generated.json. brand_yyc.py copies these
                    over the upstream art at start-up; upstream files are not changed.

Sprites the Lagoon does not draw keep the original Canadaverse artwork.

    python3 build_art.py --upstream /path/to/Krabs-Lagoon
"""
import argparse
from collections import deque
import hashlib
import io
import json
from pathlib import Path
import shutil

from PIL import Image

ROOT = Path(__file__).resolve().parent
SPRITES = {  # atlas slot -> source file
    "clusterLarge": "island-repeaters.png",
    "clusterMedium": "island-companions.png",
    "clusterSmall": "island-rooms.png",
    "nodeRepeater": "node-repeater.png",
    "nodeCompanion": "node-companion.png",
    "nodeRoom": "node-room.png",
    "nodeOther": "node-other.png",
    "nodeObserver": "node-other.png",
}
BACKDROP_SIZES = [(768, 576), (1280, 960), (2048, 1536)]


def short_hash(data):
    return hashlib.sha256(data).hexdigest()[:12]


def encode(image, fmt, **opts):
    buf = io.BytesIO()
    image.save(buf, fmt, **opts)
    return buf.getvalue()


def clear_flat_background(img, tolerance=28):
    """If a 'transparent' picture came back on a flat white/solid background,
    flood-fill that background from the corners to transparent."""
    img = img.convert("RGBA")
    alpha = img.getchannel("A")
    if alpha.getextrema()[0] < 250:  # already has real transparency
        return img, False
    w, h = img.size
    px = img.load()
    seeds = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]
    ref = px[0, 0][:3]
    seen = bytearray(w * h)
    queue = deque(seeds)
    while queue:
        x, y = queue.popleft()
        i = y * w + x
        if seen[i]:
            continue
        seen[i] = 1
        r, g, b, _ = px[x, y]
        if abs(r - ref[0]) + abs(g - ref[1]) + abs(b - ref[2]) > tolerance:
            continue
        px[x, y] = (r, g, b, 0)
        if x > 0: queue.append((x - 1, y))
        if x < w - 1: queue.append((x + 1, y))
        if y > 0: queue.append((x, y - 1))
        if y < h - 1: queue.append((x, y + 1))
    return img, True


def fit_into(img, width, height):
    """Trim transparent margins, then scale to fit the slot, centred."""
    bbox = img.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox()
    if bbox:
        img = img.crop(bbox)
    scale = min(width / img.width, height / img.height)
    img = img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.LANCZOS)
    slot = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    slot.alpha_composite(img, ((width - img.width) // 2, (height - img.height) // 2))
    return slot


def source(src, name):
    """Source picture by name; .png or .webp both accepted."""
    for path in (src / name, (src / name).with_suffix(".webp")):
        if path.is_file():
            return path
    return src / name


def build(src, upstream_art, out, log=print):
    manifest = json.loads((upstream_art / "runtime-manifest.generated.json").read_text())
    missing = sorted({f for f in [*SPRITES.values(), "bg-lagoon.png"] if not source(src, f).is_file()})
    if missing:
        raise SystemExit(f"Missing in {src}: {', '.join(missing)}")
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    # Background: crop to 4:3 around the centre, then the three sizes in WebP and AVIF.
    bg = Image.open(source(src, "bg-lagoon.png")).convert("RGB")
    target = 4 / 3
    if bg.width / bg.height > target:
        w = round(bg.height * target)
        bg = bg.crop(((bg.width - w) // 2, 0, (bg.width - w) // 2 + w, bg.height))
    else:
        h = round(bg.width / target)
        bg = bg.crop((0, (bg.height - h) // 2, bg.width, (bg.height - h) // 2 + h))
    backdrops = []
    for width, height in BACKDROP_SIZES:
        sized = bg.resize((width, height), Image.LANCZOS)
        for fmt, ext, mime, opts in (("WEBP", "webp", "image/webp", {"quality": 84, "method": 6}),
                                     ("AVIF", "avif", "image/avif", {"quality": 62})):
            data = encode(sized, fmt, **opts)
            name = f"bearspaw-backdrop-{width}.{short_hash(data)}.{ext}"
            (out / name).write_bytes(data)
            backdrops.append({"filename": name, "type": mime, "width": width, "height": height, "bytes": len(data)})
    log(f"background: {bg.width}x{bg.height} source -> {len(backdrops)} files")

    # Sprite sheet: start from the upstream sheet, replace the slots the Lagoon draws.
    atlas_meta = manifest["atlas"]
    atlas = Image.open(upstream_art / atlas_meta["filename"]).convert("RGBA")
    for slot, file in SPRITES.items():
        s = atlas_meta["sprites"][slot]
        img, cleared = clear_flat_background(Image.open(source(src, file)))
        if cleared:
            log(f"note: {file} had no transparency; its flat background was removed")
        box = (s["x"], s["y"], s["x"] + s["width"], s["y"] + s["height"])
        atlas.paste(Image.new("RGBA", (s["width"], s["height"]), (0, 0, 0, 0)), box)
        atlas.alpha_composite(fit_into(img, s["width"], s["height"]), (s["x"], s["y"]))
        s["source"] = f"bearspaw/{file}"
    data = encode(atlas, "WEBP", quality=90, method=6)
    atlas_name = f"bearspaw-runtime-atlas.{short_hash(data)}.webp"
    (out / atlas_name).write_bytes(data)
    atlas_meta.update({"filename": atlas_name, "bytes": len(data)})
    log(f"sprite sheet: {len(SPRITES)} slots replaced -> {atlas_name}")

    manifest.update({"derivedAt": "bearspaw", "backdrops": backdrops, "atlas": atlas_meta,
                     "provenance": "Bearspaw Den Mesh artwork (MeshMonitoring); unused sprites are the original Canadaverse Lagoon artwork."})
    (out / "runtime-manifest.generated.json").write_text(json.dumps(manifest, indent=1))
    return manifest


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--src", type=Path, default=ROOT / "art-src")
    p.add_argument("--upstream", type=Path, required=True, help="Krabs Lagoon checkout (pinned commit)")
    p.add_argument("--out", type=Path, default=ROOT / "overlay" / "art")
    a = p.parse_args()
    build(a.src, a.upstream / "public" / "art", a.out)


if __name__ == "__main__":
    main()
