# Hello, Elianna Roci 🎀

Elianna's first days, told as a timeline of chapters, plus a special chapter
of photos taken by Ate Eoann.

Live page (once GitHub Pages is on): https://meandbhabi.github.io/HelloEliannaRoci/

## Adding photos from Google Drive (easiest)

Drop photos and videos into the album's subfolder of the Drive folder
**"Hello Elianna Roci (website photos)"**. Every 15 minutes GitHub checks the
folder and, if anything is new, changed or deleted, updates the page. To
update straight away: Actions tab → **Publish the page** → **Run workflow**.

- Each subfolder's name starts with the album id (`01-delivery (The delivery)`).
  Keep that first word as it is; the rest of the name can be anything.
- No file-size limit like GitHub's 25 MB, so longer videos are fine.
- Delete a file in Drive and it leaves the page at the next check.
- The originals stay private in Drive. The website only has small copies with
  the photo data (including location) removed.

Set up once: a Google Cloud service account that can read the folder, its JSON
key in the repo secret `GDRIVE_SERVICE_ACCOUNT`, and the folder shared with the
account's email as Viewer. The folder id is `drive.folder` in chapters.json.
See drive_sync.py.

## Adding photos on GitHub (from a phone or computer)

1. On github.com open this repo, then the `photos` folder.
2. Open the chapter's folder:

   | Folder | Chapter |
   |---|---|
   | `01-delivery` | The delivery |
   | `02-day0-room-in` | Day 0 · Room-in and family visits |
   | `03-meeting-ate-eoann` | First moments with Ate Eoann |
   | `04-by-ate-eoann` | Ate Eoann's special coverage (photos she took; its own section after the timeline, listed under "specials" in chapters.json) |
   | `05-day2-visits` | Day 2 · Visits |
   | `06-day3-visits` | Day 3 · Visits |
   | `07-going-home` | Going home |

3. **Add file → Upload files**, drop the photos in, then **Commit changes**.
4. About two minutes later the page updates by itself.

Any size works (iPhone HEIC too). The site makes small, fast copies and
sorts each chapter by the time the photos were taken.

**Videos** go in the same folders as photos (`.mp4`, `.mov`, and so on).
The site turns each one into a smaller web video with a play badge, and
it plays in the photo viewer. GitHub's upload page takes files up to
25 MB each, which is roughly 10 to 20 seconds of phone video; for longer
clips, send them to Claude or trim them first. A new video adds a minute
or two to the update.

**Privacy:** the website's copies have all photo data removed, including
location. The original files you upload stay in this repo, though, so if
the repo is public anyone who digs into it can download them with their
location tags. If that matters, turn off location for the camera before
taking photos, or keep sensitive ones out.

## Changing the words

Edit `chapters.json` (pencil icon on github.com):

- `site`: her name, `born` date, `bornTime` (like `"17:42"`), `weight`,
  `length`, and `cover`, the big photo at the top, written as
  `"01-delivery/IMG_1234.jpg"`. Leave a value as `""` to hide it.
  A cover photo that belongs in no album goes in `photos/cover/`, written as
  `"cover/IMG_1234.jpg"`.
- Each chapter: `title`, `date` (leave `""` to use the photos' own date)
  and `text`.
- `captions` puts a caption on a photo, by its file name:
  `"captions": { "IMG_1234.jpg": "First cuddle 💗" }`

To add a chapter (say Day 1), add an entry to `chapters` in the order you
want it and create a folder `photos/<its id>/` with the photos.

## How it works

`build.py` turns `photos/` and `chapters.json` into the site in `_site/`.
The workflow in `.github/workflows/pages.yml` runs it on every push and
publishes the result to GitHub Pages.
