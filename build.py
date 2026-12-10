"""Build the Hello Elianna Roci site into _site/.

For every chapter in chapters.json, read the photos in photos/<chapter id>/,
turn them the right way up, and save a web-sized copy and a thumbnail.
The copies are fresh JPEGs with no metadata, so a phone's location tags
never reach the website. The time each photo was taken is kept (in
data/photos.json) so the page can sort and label them.

Run locally:  pip install pillow pillow-heif && python build.py
"""
import json
import re
import shutil
import sys
from pathlib import Path

from PIL import Image, ImageOps

try:  # iPhone HEIC photos
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "_site"
WEB_EDGE, THUMB_EDGE = 1800, 720
EXTS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"}
STATIC = ["index.html", "chapters.json"]


def taken_at(img):
    """'YYYY-MM-DDTHH:MM:SS' from the camera's own clock, or ''."""
    try:
        exif = img.getexif()
        raw = exif.get_ifd(0x8769).get(36867) or exif.get(306) or ""   # DateTimeOriginal, DateTime
        m = re.match(r"(\d{4}):(\d{2}):(\d{2})[ :T](\d{2}):(\d{2}):(\d{2})", str(raw))   # some cameras use ":" between date and time
        return "{}-{}-{}T{}:{}:{}".format(*m.groups()) if m else ""
    except Exception:
        return ""


def save(img, path, edge, quality):
    im = img.copy()
    im.thumbnail((edge, edge), Image.LANCZOS)
    im.save(path, "JPEG", quality=quality, optimize=True, progressive=True)
    return im.size


def main():
    cfg = json.loads((ROOT / "chapters.json").read_text(encoding="utf-8"))
    chapters = cfg.get("chapters", []) + cfg.get("specials", [])   # specials sit outside the timeline
    if (ROOT / "photos" / "cover").is_dir():   # photos/cover/ holds the top photo when it is in no album
        chapters.append({"id": "cover"})
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "data").mkdir(parents=True)
    for name in STATIC:
        shutil.copy2(ROOT / name, OUT / name)
    (OUT / ".nojekyll").write_text("")

    data, problems = {}, []
    loose = [p.name for p in (ROOT / "photos").glob("*") if p.is_file() and p.suffix.lower() in EXTS]
    if loose:
        print("::warning::%d photo(s) are loose in photos/ and not in any album; move them into a chapter folder: %s"
              % (len(loose), ", ".join(sorted(loose))))
    for ch in chapters:
        cid = ch["id"]
        src_dir, out_dir = ROOT / "photos" / cid, OUT / "photos" / cid
        out_dir.mkdir(parents=True, exist_ok=True)
        captions = ch.get("captions") or {}
        turns = ch.get("turn") or {}
        items, used = [], set()
        files = sorted(p for p in src_dir.glob("*") if p.is_file() and p.suffix.lower() in EXTS) if src_dir.is_dir() else []
        for f in files:
            try:
                with Image.open(f) as raw:
                    taken = taken_at(raw)
                    img = ImageOps.exif_transpose(raw).convert("RGB")
                turn = turns.get(f.name, "")   # fix sideways photos without touching the original
                if turn == "left":
                    img = img.rotate(90, expand=True)
                elif turn == "right":
                    img = img.rotate(-90, expand=True)
            except Exception as err:
                problems.append(f"{cid}/{f.name}: {err}")
                continue
            stem = re.sub(r"[^\w-]+", "-", f.stem).strip("-").lower() or "photo"
            base, n = stem, 2
            while stem in used:
                stem, n = f"{base}-{n}", n + 1
            used.add(stem)
            w, h = save(img, out_dir / f"{stem}.jpg", WEB_EDGE, 82)
            save(img, out_dir / f"{stem}-t.jpg", THUMB_EDGE, 78)
            items.append({
                "file": f.name,
                "src": f"photos/{cid}/{stem}.jpg",
                "thumb": f"photos/{cid}/{stem}-t.jpg",
                "w": w, "h": h,
                "taken": taken,
                "caption": captions.get(f.name, ""),
            })
        items.sort(key=lambda it: (it["taken"] or "9999", it["file"].lower()))
        data[cid] = items
        print(f"{cid}: {len(items)} photo(s)")

    (OUT / "data" / "photos.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    for p in problems:
        print("Skipped (could not open):", p, file=sys.stderr)


if __name__ == "__main__":
    main()
