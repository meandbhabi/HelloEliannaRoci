"""Copy the photos and videos from the Google Drive folder into .cache/drive/.

The Drive folder (its id is "drive" in chapters.json) holds one subfolder per
album, named after the album's id, like "01-delivery (The delivery)": the text
before the first space has to match an id in chapters.json (or "cover").

It signs in as a Google Cloud service account whose JSON key is in the
GDRIVE_SERVICE_ACCOUNT environment variable (a GitHub secret). The account
only sees folders shared with it, and only reads them.

Files that are already here and unchanged are not downloaded again. Files
removed from Drive are removed here too. build.py reads .cache/drive/<id>/
next to photos/<id>/.

When run in GitHub Actions it writes "changed=true|false" to $GITHUB_OUTPUT,
so a scheduled run can skip publishing when nothing in Drive changed.

Run locally:  pip install google-auth requests && GDRIVE_SERVICE_ACCOUNT="$(cat key.json)" python drive_sync.py
"""
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEST = ROOT / ".cache" / "drive"
MANIFEST = ROOT / ".cache" / "drive-manifest.json"
API = "https://www.googleapis.com/drive/v3/files"
MEDIA = re.compile(r"\.(jpe?g|png|webp|heic|heif|mp4|mov|m4v|webm|3gp|mkv|avi)$", re.I)


def output(**kv):
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a") as fh:
            for k, v in kv.items():
                fh.write(f"{k}={v}\n")


def session():
    from google.oauth2 import service_account
    from google.auth.transport.requests import AuthorizedSession
    info = json.loads(os.environ["GDRIVE_SERVICE_ACCOUNT"])
    creds = service_account.Credentials.from_service_account_info(
        info, scopes=["https://www.googleapis.com/auth/drive.readonly"])
    return AuthorizedSession(creds)


def children(s, folder):
    out, token = [], None
    while True:
        r = s.get(API, params={
            "q": f"'{folder}' in parents and trashed = false",
            "fields": "nextPageToken, files(id, name, mimeType, md5Checksum, size, modifiedTime, shortcutDetails)",
            "pageSize": 1000, "supportsAllDrives": True, "includeItemsFromAllDrives": True,
            **({"pageToken": token} if token else {}),
        }, timeout=60)
        r.raise_for_status()
        js = r.json()
        out += js.get("files", [])
        token = js.get("nextPageToken")
        if not token:
            return out


def safe(name):
    name = re.sub(r"[\\/:*?\"<>|\x00-\x1f]+", "_", name).strip(" .")
    return name or "file"


def main():
    cfg = json.loads((ROOT / "chapters.json").read_text(encoding="utf-8"))
    folder = (cfg.get("drive") or {}).get("folder", "")
    if not folder or not os.environ.get("GDRIVE_SERVICE_ACCOUNT"):
        print("Google Drive sync is not set up (no folder id or no GDRIVE_SERVICE_ACCOUNT secret); skipping.")
        output(changed="false")
        return
    ids = {c["id"] for c in cfg.get("chapters", []) + cfg.get("specials", [])} | {"cover"}

    s = session()
    try:
        subs = children(s, folder)
    except Exception as err:
        print(f"::error::Could not read the Google Drive folder. Is it shared with the service account? ({err})")
        sys.exit(1)

    wanted = {}   # local path -> file record
    for sub in subs:
        if sub["mimeType"] != "application/vnd.google-apps.folder":
            continue
        cid = sub["name"].split(" ")[0].strip()
        if cid not in ids:
            print(f"::warning::Drive folder '{sub['name']}' matches no album id; skipped. Start its name with one of: {', '.join(sorted(ids))}")
            continue
        names = set()
        for f in children(s, sub["id"]):
            if f["mimeType"] == "application/vnd.google-apps.shortcut":
                det = f.get("shortcutDetails") or {}
                try:
                    r = s.get(f"{API}/{det['targetId']}", params={
                        "fields": "id, name, mimeType, md5Checksum, size, modifiedTime", "supportsAllDrives": True}, timeout=60)
                    r.raise_for_status()
                    f = {**r.json(), "name": f["name"]}
                except Exception:
                    continue
            if not MEDIA.search(f["name"]) and not f["mimeType"].startswith(("image/", "video/")):
                continue
            name = safe(f["name"])
            if name.lower() in names:   # two files with one name: keep both
                stem, dot, ext = name.rpartition(".")
                name = f"{stem}-{f['id'][:6]}.{ext}" if dot else f"{name}-{f['id'][:6]}"
            names.add(name.lower())
            wanted[f"{cid}/{name}"] = {"id": f["id"], "v": f.get("md5Checksum") or f.get("modifiedTime", ""), "size": f.get("size", "")}

    old = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    got = 0
    for rel, rec in sorted(wanted.items()):
        path = DEST / rel
        if path.exists() and old.get(rel, {}).get("v") == rec["v"]:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".part")
        with s.get(f"{API}/{rec['id']}", params={"alt": "media", "supportsAllDrives": True}, stream=True, timeout=300) as r:
            r.raise_for_status()
            with open(tmp, "wb") as fh:
                for chunk in r.iter_content(1 << 20):
                    fh.write(chunk)
        tmp.replace(path)
        got += 1
        print("Downloaded", rel)

    gone = 0
    if DEST.exists():
        for p in DEST.rglob("*"):
            if p.is_file() and p.relative_to(DEST).as_posix() not in wanted:
                p.unlink()
                gone += 1
                print("Removed (no longer in Drive)", p.relative_to(DEST).as_posix())

    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(wanted, indent=1, sort_keys=True))
    changed = got > 0 or gone > 0 or set(old) != set(wanted)
    print(f"Google Drive: {len(wanted)} file(s); {got} new or changed, {gone} removed.")
    output(changed="true" if changed else "false")


if __name__ == "__main__":
    main()
