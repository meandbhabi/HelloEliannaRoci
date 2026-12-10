"""Build the Hello Elianna Roci site into _site/.

For every chapter in chapters.json, read the photos in photos/<chapter id>/,
turn them the right way up, and save a web-sized copy and a thumbnail.
The copies are fresh JPEGs with no metadata, so a phone's location tags
never reach the website. The time each photo was taken is kept (in
data/photos.json) so the page can sort and label them.

Videos (.mp4, .mov, ...) are re-encoded with ffmpeg into small web MP4s
(H.264, no metadata) plus a poster frame. Encodes are cached in .cache/
so a push only encodes the videos that are new.

Run locally:  pip install pillow pillow-heif && python build.py   (videos also need ffmpeg)
"""
import hashlib
import json
import re
import shutil
import subprocess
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
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm", ".3gp", ".mkv", ".avi"}
VIDEO_EDGE = 1280
CACHE = ROOT / ".cache" / "video"
STATIC = ["index.html", "chapters.json"]


def probe(path):
    """(seconds, 'YYYY-MM-DDTHH:MM:SS' in Manila time or '') from the video's own tags."""
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
                             capture_output=True, text=True, check=True).stdout
        info = json.loads(out)
    except Exception:
        return 0.0, ""
    fmt = info.get("format", {})
    tags = {k.lower(): v for k, v in (fmt.get("tags") or {}).items()}
    for st in info.get("streams", []):
        for k, v in (st.get("tags") or {}).items():
            tags.setdefault(k.lower(), v)
    taken = ""
    raw = tags.get("com.apple.quicktime.creationdate") or tags.get("creation_time") or ""
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2}):(\d{2})(?:\.\d+)?(Z|[+-]\d{2}:?\d{2})?", raw)
    if m:
        from datetime import datetime, timedelta, timezone
        y, mo, d, hh, mi, ss, tz = m.groups()
        t = datetime(int(y), int(mo), int(d), int(hh), int(mi), int(ss))
        if tz:   # an absolute time: show it on the Manila clock
            off = 0 if tz == "Z" else (1 if tz[0] == "+" else -1) * (int(tz[1:3]) * 60 + int(tz[-2:]))
            t = t - timedelta(minutes=off) + timedelta(hours=8)
        taken = t.strftime("%Y-%m-%dT%H:%M:%S")
    try:
        dur = float(fmt.get("duration") or 0)
    except ValueError:
        dur = 0.0
    return dur, taken


def encode_video(src, turn):
    """Encode src into a cached web MP4 and a poster frame. Returns (mp4, poster) paths in the cache."""
    h = hashlib.sha256()
    with open(src, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    key = h.hexdigest()[:20] + (f"-{turn}" if turn else "")
    CACHE.mkdir(parents=True, exist_ok=True)
    mp4, poster = CACHE / f"{key}.mp4", CACHE / f"{key}.jpg"
    if mp4.exists() and poster.exists():
        return mp4, poster
    vf = [f"scale='if(gt(iw,ih),min({VIDEO_EDGE},iw),-2)':'if(gt(iw,ih),-2,min({VIDEO_EDGE},ih))'"]
    if turn == "left":
        vf.insert(0, "transpose=2")
    elif turn == "right":
        vf.insert(0, "transpose=1")
    vf.append("format=yuv420p")
    tmp = mp4.with_suffix(".part.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-map", "0:v:0", "-map", "0:a:0?",
                    "-vf", ",".join(vf), "-c:v", "libx264", "-preset", "medium", "-crf", "24", "-profile:v", "high",
                    "-c:a", "aac", "-b:a", "128k", "-ac", "2",
                    "-map_metadata", "-1", "-map_chapters", "-1", "-movflags", "+faststart", str(tmp)], check=True)
    # poster: a frame half a second in (the very first frame is often dark or blurry)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", "0.5", "-i", str(tmp), "-frames:v", "1", "-q:v", "3", str(poster)], check=True)
    if not poster.exists() or poster.stat().st_size == 0:
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(tmp), "-frames:v", "1", "-q:v", "3", str(poster)], check=True)
    tmp.rename(mp4)
    return mp4, poster


def taken_at(img):
    """'YYYY-MM-DDTHH:MM:SS' from the camera's own clock, or ''."""
    try:
        exif = img.getexif()
        raw = exif.get_ifd(0x8769).get(36867) or exif.get(306) or ""   # DateTimeOriginal, DateTime
        m = re.match(r"(\d{4}):(\d{2}):(\d{2})[ :T](\d{2}):(\d{2}):(\d{2})", str(raw))   # some cameras use ":" between date and time
        return "{}-{}-{}T{}:{}:{}".format(*m.groups()) if m else ""
    except Exception:
        return ""


def dhash(img, n=16):
    """A 256-bit fingerprint of what a photo looks like, for spotting the same photo
    uploaded twice (re-saved, resized or renamed). One per quarter turn."""
    small = img.convert("L").resize((n + 1, n + 1), Image.LANCZOS)
    out = []
    for k in range(4):
        g = small.rotate(90 * k, expand=True)
        px = g.tobytes()
        bits = 0
        for y in range(n):
            for x in range(n):
                bits = (bits << 1) | (px[y * (n + 1) + x] > px[y * (n + 1) + x + 1])
        out.append(bits)
    return out


DUP_BITS = 20   # out of 256: closer than this counts as the same photo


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
    loose = [p.name for p in (ROOT / "photos").glob("*") if p.is_file() and p.suffix.lower() in EXTS | VIDEO_EXTS]
    if loose:
        print("::warning::%d photo(s) are loose in photos/ and not in any album; move them into a chapter folder: %s"
              % (len(loose), ", ".join(sorted(loose))))
    for ch in chapters:
        cid = ch["id"]
        src_dir, out_dir = ROOT / "photos" / cid, OUT / "photos" / cid
        out_dir.mkdir(parents=True, exist_ok=True)
        captions = ch.get("captions") or {}
        turns = ch.get("turn") or {}
        items, used, seen = [], set(), []   # seen: (fingerprints, file name)
        # an album's files: photos/<id>/ in this repo, plus .cache/drive/<id>/ copied from Google Drive by drive_sync.py
        files = []
        for d in (src_dir, ROOT / ".cache" / "drive" / cid):
            if d.is_dir():
                files += sorted(p for p in d.glob("*") if p.is_file() and p.suffix.lower() in EXTS | VIDEO_EXTS)
        for f in files:
            stem = re.sub(r"[^\w-]+", "-", f.stem).strip("-").lower() or "photo"
            base, n = stem, 2
            while stem in used:
                stem, n = f"{base}-{n}", n + 1
            if f.suffix.lower() in VIDEO_EXTS:
                try:
                    dur, taken = probe(f)
                    mp4, poster = encode_video(f, turns.get(f.name, ""))
                    shutil.copy2(mp4, out_dir / f"{stem}.mp4")
                    with Image.open(poster) as pimg:
                        pimg = pimg.convert("RGB")
                        w, h = save(pimg, out_dir / f"{stem}.jpg", WEB_EDGE, 82)
                        save(pimg, out_dir / f"{stem}-t.jpg", THUMB_EDGE, 78)
                except Exception as err:
                    problems.append(f"{cid}/{f.name}: {err}")
                    continue
                used.add(stem)
                items.append({
                    "file": f.name,
                    "src": f"photos/{cid}/{stem}.jpg",
                    "thumb": f"photos/{cid}/{stem}-t.jpg",
                    "video": f"photos/{cid}/{stem}.mp4",
                    "duration": round(dur, 1),
                    "w": w, "h": h,
                    "taken": taken,
                    "caption": captions.get(f.name, ""),
                })
                continue
            try:
                with Image.open(f) as raw:
                    taken = taken_at(raw)
                    img = ImageOps.exif_transpose(raw).convert("RGB")
                fp = dhash(img)
                best = min(((min(bin(fp[0] ^ o).count("1") for o in ofp), name) for ofp, name in seen), default=(999, ""))
                if best[0] < DUP_BITS:
                    print(f"{cid}: skipped {f.name}, the same photo as {best[1]} (difference {best[0]})")
                    continue
                if best[0] < 60:
                    print(f"{cid}: kept {f.name}, similar to {best[1]} (difference {best[0]})")
                seen.append((fp, f.name))
                turn = turns.get(f.name, "")   # fix sideways photos without touching the original
                if turn == "left":
                    img = img.rotate(90, expand=True)
                elif turn == "right":
                    img = img.rotate(-90, expand=True)
            except Exception as err:
                problems.append(f"{cid}/{f.name}: {err}")
                continue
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
        nv = sum(1 for it in items if it.get("video"))
        print(f"{cid}: {len(items) - nv} photo(s), {nv} video(s)")

    (OUT / "data" / "photos.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    for p in problems:
        print("::warning::Skipped (could not open):", p)


if __name__ == "__main__":
    main()
