# PMV Nexus Guide

PMV Nexus downloads, organizes, re-encodes and de-duplicates videos from PMVHaven
(and its sister sites porntubeai.com and hmvhaven.com) through a web app you run on your own machine.

## Getting started

### Requirements
- **Python 3.12 to 3.14**
- **FFmpeg** (both `ffmpeg` and `ffprobe`) on your PATH
- **MediaInfo** (bundled with `pymediainfo` on Windows)

**Management → Tools** shows which of these are installed and how to fix anything missing.

### Install
**Windows:** run **`PMV-Nexus-Setup-<version>.exe`** from the project's Releases page. It installs
everything (Python too, if the PC has none — it says so first), asks whether to start with a new library or from a
backup, where the videos and cache go, and the port, and offers a Start-menu / desktop shortcut, starting with
Windows, or running as a Windows service. **Linux / macOS:** `./install.sh` does the same in the console (and can
set up a systemd user service). **Cancel** works at every step of Setup and undoes what it did so far (it asks first and lists it). If Setup fails, the details are in **`C:\Logs`** (`PMVNexus-install-<date>-<time>.log`) —
attach that file when you report the problem.

**Windows warnings (the app isn't code-signed):** SmartScreen may say it protected your PC — **More info → Run
anyway** (the `.sha256` file on the Releases page lets you check the download first: `Get-FileHash` in PowerShell).
An antivirus may also block or remove `PMVNexus.exe` or files in the app's `.venv`. Setup says so when it sees that
(and so does the launcher if it happens later): restore the file from the antivirus's quarantine, allow the
PMV Nexus folder there (by default `%LOCALAPPDATA%\Programs\PMV Nexus`) and run Setup again.

**Windows without Setup:** double-click **`install.bat`** in the app folder. It installs everything the app needs (into `.venv`)
and asks for a **backup zip** to set up from (see *Backups → Scenario 3*) — or, for a new setup, where the
**folders** go (videos, thumbnails & previews, logins, database, backups, logs; Enter keeps the defaults inside the
app folder, a number changes one) and the **port** (Enter = 8676).
By hand, on any OS:
```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
```

### Configure
The first start creates `config.yaml` from `config.example.yaml`. Set `download.output_dir` (videos) and
`download.cache_dir` (thumbnails, previews, metadata) in it — by default both are inside `data/`.
No `.env` file is needed: accounts and credentials are set up in the app.

### Start the app
- **Windows, installed with Setup:** the Start-menu shortcut. The app runs with a **tray icon** (no window): click it
  to open the app, hover to see what it's doing, right-click for the log folder or **Exit**. "PMV Nexus (console)"
  runs it with its log window instead. **Server Settings → Opening the app** (also asked by Setup): open the browser
  when the shortcut starts the app or not, and a browser other than the default (e.g. a Firefox or Chrome profile —
  only changeable on the computer the app runs on, because it's a program the app starts).
- **Windows:** double-click `start.bat`. It uses `.venv` automatically if it exists.
- **Any OS:** `python run.py` from the project folder.

Open `http://localhost:8676`. Another port: set `server.port` in `config.yaml` and restart (`server.host:
"127.0.0.1"` makes the app reachable from this computer only). `run.py --port 9000` (or `start.bat --port 9000`)
uses another port for one run.

**First start:** the console window shows a **setup code**. Enter it in the browser together with a username and
password to create the admin account. Then:
0. (4.3.0) **The setup wizard** opens once for a new library (an admin, no videos yet): **Welcome**, **Site keys and
   accounts**, **Downloads and playback**, **Performers, Radar and PMVStash**, **Upkeep**, **Done** — each step shows
   the same settings as Server Settings, with **Save**; **Next** asks first when a step has changes that aren't saved.
   **Skip for now** closes it (it isn't offered again); **Server Settings → Setup wizard** (top right) opens it any
   time. The steps below are in it too.
1. Open **Server Settings → Credentials** and enter your PMVHaven **API key** (from pmvhaven.com/api-keys), plus any
   other keys you use. The app uses the sites' API only — it never signs in to them or reads their pages.

## Finding your way around

![On a phone: the library and a video's page](screenshots/phone.webp)

Everything is in the sidebar on the left (on a phone, behind the ☰ button): the **Add videos** and **Upload**
buttons, **Library**, **Discover**, **Playlists**, **Performers**, **Connections**, **Mosaic** and **Radar** (4.0.0),
**Currently Playing**, the **Server** section (admins only: **Tasks**, **Management** and
the server's **Settings**; click the *Server* heading to fold it away, and Tasks still shows while something is
running), and at the bottom **Help**, **My Settings** and **Sign out**. The sidebar button next to the app name shrinks it to icons. The interface
updates live without refreshing. 4.2.0: the first section's heading is **Library · *the machine's name*** (the computer
PMV Nexus runs on), and both headings are highlighted; **My Settings → Appearance → Sidebar density** makes the
sidebar 0–20 % tighter (10 % by default).

Tips:
- Press **/** to jump to the search box; the **?** inside it shows search examples.
- Click a performer, tag or creator anywhere to filter the library by it.
- **Creators and uploader** (3.6.0): PMVHaven names who *made* a video (its creators, sometimes several) separately
  from the account that *uploaded* it. A video is listed under both: filtering, searching (`creator:`) and "More
  from…" find it by either. The video page shows the creators, plus "uploaded by …" when that's someone else. When
  the site names no creator, the uploader counts as the creator — **Edit details → Creators** lets you add the real
  one(s) (pick an existing name or type a new one); like tags, your edit is kept through syncs. Files stay in the
  uploader's folder.
- The address bar holds the whole view (filters, sorting, page), so you can bookmark it or use Back.

![My Settings → Appearance](screenshots/settings.webp)

- **My Settings** has these tabs (and, since 4.0.0, **Mosaic view** and **Radar** — see their sections below):
  - **Appearance:** theme (or a custom theme with your own colours), text size, coloured performer/tag/music
    chips and the 💀 badge colour. Performer badges are coloured by gender (3.5.0): female pink, male blue, trans /
    non-binary light purple, not known grey; tags yellow — each colour can be changed.
  - **Library:** default sort, which thumbnail badges show, and the table hover-preview size.
  - **Video page:** how many related videos to show and which badges they get, the frames under the player, the
    starting volume, the sites for Search frame, and whether Edit details'
    suggestion lists stay open after you pick a value.
- **Library** in the sidebar takes you back to the library as you left it (filters and page), from any page; clicked
  while you're in the library, it starts afresh.
  - **Notifications:** which kinds of background updates pop up (see Notifications below).
  - **Account:** change your password; regular users can also delete their own account here.
- **Related videos** are other downloaded videos ranked by what they share with the one you're watching:
  each shared performer counts most, the same creator next, then each shared tag; a video with the same footage
  (*Shared scenes*, 3.9.0) counts like one or two shared performers. **My Settings → Video → Which related videos**
  (3.9.0): **Best matches**, or **Random from all related** — a different pick each visit when there are more related
  videos than you show (still listed best first).
- **Technical Details** (under a video's description) lists the file's video, audio and container facts, and its
  perceptual hash (**pHash**, under General). **MediaInfo…** (3.9.0, people who may edit or maintain videos) shows
  MediaInfo's full report of the file in a window — **Every field** adds MediaInfo's less common fields, **Copy**
  copies it; the server's folders are left out of it.
- **Edit details** (on a video's page or its ⋮ menu) lets you change its performers, tags, music and content
  flags, side by side — click a box to see every value already in your library, type to narrow it down, and pick. Your edits are kept when you sync,
  update or repair; **Use the site's** goes back to PMVHaven's.
- **Change thumbnail** can use one of the site's timeline frames or **any frame of the video itself**.
- The library's **Filters → Quality** picks exact qualities (480p … 8K) or "1080p or better", and
  horizontal, vertical or square videos.

Addresses from older versions (`/next/…`, `/admin/download`, `/admin/issues`, …) still work and lead to the
matching page.

## Everyday use

### Adding videos
Click **+ Add videos** and paste one or more video page URLs. Each shows up under **Tasks** while its
details are fetched and the file downloads, then moves to the **Library**. As soon as the details are
fetched, **Details** on the task opens the full video page (description, tags, performers, music, rating)
with the download status, before the file has finished downloading.

A link the library has already isn't added twice: the window says what it found instead — already in the library,
merged into another video as its duplicate, or on its way already. When the library has the video but its file is
missing or empty, adding the link downloads it again (3.11.0), keeping its details, tags, ratings and watch history.
The video's page offers the same (**Download again**) instead of a player that can't play.

### Tasks

![Tasks: what's running, what's coming up and what finished](screenshots/tasks.webp)

**Tasks** shows everything the app is working on, with live progress:
- **Library jobs** (called "Jobs running now" before 3.12.0): work that isn't about one video. That covers Scheduler jobs, duplicate scans, syncs with
  PMVHaven, backups (including ones made with **Create backup**), performer matching, repair-all, metadata syncs,
  folder moves and uploads being converted. Each shows what it's doing, how far it got (e.g. "12 of 61 done ·
  20%"), how long it has been running, and whether it was scheduled, started by hand or started automatically.
- **Videos being worked on** — **Running now / Waiting / Failed:** each video's download, re-encode or repair (and
  extensions' work). Failed downloads can be retried.
- (3.17.3) Every library job also writes a line to the log when it starts and when it ends (how it ended, how long it
  took, its summary; a failure with the error), so **Logs** still has them after a restart, when Tasks has forgotten.
- **Sharing the computer** (3.12.0): which heavy steps hold the CPU and the disk now, and which wait for them. A job
  or video waiting for its turn says so ("Waiting for the CPU · Seekbar previews: … is using it"). See *Background
  work takes turns* below.
- **Converting for watching:** every video being converted while someone watches it (**⚙ → 720p** in the player), with
  who's watching, the size and how far it got. **Stop** ends it; the viewer's player switches to the original file.
- **Coming up:** the next Scheduler runs, and a duplicate scan about to start after downloads.
- **Links to the videos** (3.5.0): a task about one video ("Finding songs: “After Party”") links its title to the
  video's page, and a job going through many videos links the one it's on now.
- **Finished in the last day:** jobs that ended, with how they went (e.g. "matched 7 · refreshed 0"). One that
  failed or says "see the log" has a **See the log** link (with permission to see the log): it opens **Management →
  Logs** showing only what was logged while it ran — the error and what led to it (only warnings and errors when it
  ran longer than 10 minutes). **✕ clear** above the list shows the whole log again.

The Scheduler page shows the same progress under a running job.

**Stop** ends a running duplicate scan, performer matching or sync with PMVHaven; what it did so far is kept. A
real sync can only be stopped while it's still reading, before it changes anything. Stopping **Repair / update all**
takes the videos still waiting out of the queue and lets the ones being repaired finish. Backups, folder moves and
metadata syncs can't be stopped halfway, because stopping them midway could leave files half-written.

Waiting downloads can be moved with **First / Up / Down / Last**. That's handy when a long download is running and
something else should go next. Waiting re-encodes have the same **First / Up / Down / Last** (3.6.0; **First** =
next, right after the one encoding now). **Waiting** lists everything in the order it will run: the download queue,
then the re-encode queue, then repairs, each by its #.
Removing a video that hasn't finished downloading also deletes its thumbnail, preview clip and details file.

#### Background work takes turns (3.12.0)

Heavy steps share the computer instead of all running at once. **Server Settings → Background work**:
- **Heavy CPU steps at once** (default 1): seekbar previews, fingerprints, the duplicate scan, re-encodes, repairs,
  uploads being converted, faces.
- **Heavy disk steps at once** (default 1; reading whole video files counts too — 1 for a hard disk, an SSD can
  take 2): fingerprints, seekbar previews, backups, folder moves.
- **CPU share for background work** (default 50 %): every background FFmpeg runs at low priority on the same cores,
  so together they never use more than this share.

Long jobs take turns video by video, so none waits for hours. Who goes first when several wait: converting a video
for watching (while one runs, new heavy steps wait — the ones running finish), then what was started for one video
(a re-encode, a repair, an upload, a download's checks), then library jobs (started by hand or by the Scheduler),
then automatic follow-ups (seekbar previews, frames, shared scenes, faces). Downloads don't wait for a turn: the
network and **Downloads at once** limit them, and a long backup would otherwise stop every download.

### Notifications
The **bell** (top of the sidebar; top right on a phone) keeps what happened in the background:
- downloads, re-encodes, repairs and uploads that finished or failed (and what extensions report);
- for admins, also jobs (scans, syncs, backups, performer matching) and low disk space.

Its badge counts unread **problems**. **Problems** shows only failures and warnings; **All** shows everything (the
newest 100, plus every unread problem however old -- 3.17.3, so the badge always has something to point at).
Reading or deleting them shows on every open page and, for the admins' notifications, for every admin.
(3.17.4) A problem that went away is marked **Resolved** by itself — greyed, no longer in the badge, kept in the list
for the history: duplicates merged, marked "not duplicates" or removed; a failed download, re-encode or repair that
went through later (or whose video was removed); low disk space once there's room; a folder that's back. It happens
as soon as it's fixed; **Checking notifications** (Tasks, a minute after start and daily — Scheduler → **Check
notifications**) finds the rest, including notices from older versions where it can tell.
Clicking one opens its menu: **Open the video** (or the page it's about), **Open Tasks** for downloads,
re-encodes, repairs, uploads and jobs, **See the log from then** (for those allowed to view logs: the couple of
minutes before it, only warnings and errors for a problem) and **Copy**. The **✕** on one deletes it (3.11.3);
**Clear** deletes them all. Each person is told about the videos they added; videos from
before 2.10.0, and ones added through the API, notify the admins.

New ones also pop up in the corner. **My Settings → Notifications** turns the pop-ups off per kind: downloads,
re-encodes & repairs, uploads, jobs (extensions' messages count as jobs). They're still kept under the bell. If the app loses the connection
to the server, a banner says so until it's back, and every page (except a video's, whose player keeps playing what it
already has) shows "Can't reach the server" instead of its content; the page comes back, refreshed, by itself.

### Low disk space
When the drive with the videos (or the app's data) has less than **10%** free, downloads stop. Any download in
progress goes back to the queue, and its partial file is deleted to give the space back. A red banner tells
everyone, and the admins get a notification. Re-encodes and everything else carry on. Once there's more than
11% free, downloads start again by themselves. Change the limit (or set 0 to turn it off) in
**Server Settings → Download → Stop downloads below (% free)**; the current free space is shown there.

### Re-encoding
**Re-encode…** in a video's ⋮ menu (or on its page) converts it to a more efficient codec to save space. The default
codec, each codec's quality (CRF) and speed preset, the options (copy AAC audio, downscale to 1080p, remove chapters,
keep the original as "_old") and how many CPU cores an encode may use are set under **Server Settings → Re-encode**:
- **HEVC (H.265)** plays almost everywhere — the usual choice.
- **AV1** makes smaller files but encodes slower, and some older devices can't play it.
- **AVC (H.264)** (3.3.1) plays on every device, but files get bigger: for an HEVC or AV1 video an older TV, phone
  or editor can't play, not to save space. The video was already compressed once, so each re-encode loses a little;
  the default **CRF 20** (preset medium) keeps that loss too small to see, and the file usually ends up bigger than
  the HEVC/AV1 one (up to about twice). 18 is safer still (bigger); above 23 the loss starts to show.

Any codec can go to any other (HEVC ↔ AV1, either to AVC, AVC to either), only not to the one the video is already in
— except to make a video **larger than 1080p smaller** (3.4.0): with **Downscale to 1080p if larger** on, the
Re-encode window also offers the codec it's in, e.g. an 8K HEVC video → 1080p HEVC. Making it smaller always means a
re-encode (the picture itself changes). Library → Select → Re-encode still skips videos already in the chosen codec.

Before the new file replaces the original (3.17.3), the app checks it: it must have a picture, keep the sound the
original had, and be as long (within 2 seconds, or 2 % for long videos). If it isn't, the original stays, the new
file is deleted and the re-encode shows as failed with the reason (and a notification). With **Keep the original
file as "_old"** on, an earlier "_old" copy is never overwritten: the next one is "_old (2)", "_old (3)"... If the
app was closed just after the new file was put in place, the video counts as re-encoded at the next start (it used
to be re-encoded a second time).

**Re-encode…** opens a window to pick the codec (the one the video is already in can't be picked; AV1 videos can be
turned into HEVC or AVC for devices that struggle with AV1). It shows that codec's settings from Server Settings, which you
can change for **this re-encode only** (switching codec shows the other codec's settings; **Back to the server's
settings** undoes your changes). Many at once: **Select** in the library → **Re-encode…**, the same window.
**Check the file first** (3.9.0, Server Settings → Re-encode, on by default): before each re-encode the file is
checked — FFmpeg reads every packet, then decodes a few seconds at 10 %, 50 % and 90 %. A damaged file isn't re-encoded
(the re-encode would fail late or keep the damage): it's marked failed with what was found, counted as a try, and a
notification says so; the original stays as it is. Tasks shows "Checking the file before re-encoding" meanwhile, and
**Cancel** stops the check too. It takes a few seconds to a minute per video (reading the whole file once).
**Without the window:** untick **Ask for the codec and settings each time** (Server Settings → Re-encode) and
**Re-encode** queues the video straight away in the default codec with the settings there (Library → Select just
confirms); a video already in that codec still gets the window, to pick the other codec.
**Switching it off:** the **Re-encoding** switch at the top of **Server Settings → Re-encode** removes "Re-encode"
everywhere for everyone and refuses new re-encodes (queued ones still finish and can be cancelled); converting
uploads isn't affected. AV1 needs an FFmpeg build with SVT-AV1 (the Re-encode tab warns if it's missing).

### Uploading your own videos
**Upload** (sidebar, under Add videos) adds a video from your computer:
1. Choose or drop the file and fill in the title, creator, upload date, description, performers, tags, music and
   content flags (the lists show every existing value and stay open while you pick). Press **Upload** (with
   progress; you can cancel).
2. The file is checked — uploads are handled **one at a time, in the order they arrived** (the page shows your
   place in line; you can cancel while waiting). Only **.mp4 .m4v .mkv .webm .mov .avi .wmv .ts** files can be
   picked; anything else is refused before it's sent. The server then makes sure the file really is that kind of
   video (its first bytes), scans it with the server's antivirus when there is one (Microsoft Defender or ClamAV —
   **Server Settings → Uploads → Virus scan**; **Test the scanner** there shows what the antivirus answers), optionally
   looks the file's fingerprint up on VirusTotal (below), and checks FFmpeg finds a video track in it. Every upload is then
   re-written, so only its picture and sound are kept: one browsers can play is re-packed into a clean MP4 — quick,
   and the picture isn't touched. Anything else has to be
   **re-encoded**: pick **AVC (H.264)** (plays everywhere), **HEVC** or **AV1**, its quality (CRF) and preset, and
   press **Convert and add** (with progress). The admin sets the suggested codec in **Server Settings → Uploads**,
   and can make this happen automatically without asking. The video joins the library only once this is done.
3. **Thumbnail:** click one of the frames spread over the video, pick any moment with the slider (**Use this
   frame**), or **Upload an image**.
4. **Preview clip:** the hover preview is 5 short clips. Move each with its slider (they stay inside the video
   and never overlap), ▶ to watch one or **Play all clips** — quietly, at 5% volume, with a volume slider — add
   or remove clips, then **Make the preview**. Or keep the automatic one.

It's saved like a download — `<download folder>/<creator>/<creator> - <date> - <title> [<id>].mp4`. Uploaded videos
with details you typed aren't linked to PMVHaven: no "Open on PMVHaven", they're skipped by Sync with PMVHaven, and
Repair just remakes the thumbnail, preview and details from the file.

**A video you downloaded before you had the app (3.17.0).** **Details** at the top of the form has three choices:
- **Type them** — as above.
- **From a PMVHaven link** — paste the video's PMVHaven page link and **Look up**: the page shows what PMVHaven has
  (title, creator, date, description, how many performers, tags and songs). Upload the file and it becomes *that*
  PMVHaven video, as if the app had downloaded it: its PMVHaven id and link, the site's details, named and saved like
  a download, synced and repaired like one. Its date acquired is the file's own date.
- **PMVHaven link + my details** — the same, plus what you type: performers, tags, music and content flags are
  **added** to PMVHaven's. A title, creator, upload date or description you typed differently than PMVHaven's is a
  conflict: before the upload starts, a window shows each one side by side — pick **Mine** or **PMVHaven** for each,
  or **Use all mine / Use all PMVHaven's**. Leave a field empty to just use PMVHaven's. What you keep instead of the
  site's stays when the video is synced or repaired (lists as hand edits, the description and upload date too —
  **Edit details** can set those two back to the site's).

A video the library already has can't be uploaded this way (a failed download of it is replaced by your file; one
still queued has to be removed from the queue first). If it was added while your file was being checked, the upload
stops and your file is deleted — the library's video isn't touched. Only links of the configured sites work.

If the app is closed after your file arrived but before it was added (3.17.3), the file is deleted at the next start
— uploads waiting in line aren't kept over a restart — and you get a notification **Upload lost** to upload it again
(before, it was deleted without a word).

**Fingerprint check (VirusTotal):** with a free VirusTotal API key in **Server Settings → Credentials** (**Test key**
there checks it with VirusTotal's harmless test file), the
upload's SHA-256 fingerprint (not the file) is looked up there. A file that antivirus engines on VirusTotal flag is
refused. Most personal videos are simply unknown to VirusTotal, which is fine — this catches *known* bad files, it
doesn't scan new ones. **Off** (default), **On** (lookup errors are ignored), or **Required** (an upload is refused
when the lookup fails, e.g. after the free 4-a-minute / 500-a-day limit). Every lookup and VirusTotal's answer is in
**Management → Logs** (search "VirusTotal"), and the Upload page lists the checks that ran when it's done.

Limits (Server Settings → Uploads): the largest file (50 GB), how many unfinished uploads one person may have (10),
and enough free disk space for the file twice. Files left half-uploaded by a crash or restart are deleted when the
app starts.

### Library

![The library in the grid view](screenshots/library.webp)

- Admins switch between **Grid**, **List** and **Table** views; everyone else always gets the grid.
- Sort by **date acquired** (when the file arrived — downloaded or uploaded), **uploaded to PMVHaven**, title,
  creator, rating, views, duration, size or resolution (videos with no known upload date come last) — or
  **Random** (3.4.1): the order button becomes **Shuffle again** (🔀), a new order each click. The order is kept in
  the address, so the next page, Back and a reload keep it; a smart playlist saved from it keeps that order too.
  As your default sort (My Settings → Library), every visit to the library starts with a new order.
- **Favourite performers** (3.5.0): videos with one of your favourite performers first; the order button puts them
  last instead. Within each group, newest acquired first.
- **Filters** opens over the videos and stays at the top while you scroll, until you close it.
- **✕** next to the search box (3.5.0) clears the search and every filter (the search too since 3.6.0); the sort stays.
- Filter by tags, performers, codec, quality, orientation, duration, rating and 💀 removed-from-site, and sort by any column.
- **In playlist** (4.2.0): videos in any of the playlists you pick — yours and the shared ones you can see — with any
  other filter on top (e.g. your "favorite videos" playlist, only 1080p). It's kept in the link, a saved search and a
  smart playlist (a smart playlist can name other playlists; one that names itself simply finds nothing). The Filters
  panel's colour: **My Settings → Library → Filters background**.
- **Duration** (3.5.0): a slider with two handles (shortest, longest) that snap to 0–10 minutes, then 12, 15, 20, 25,
  30, 45, 60 minutes and **∞** (no limit); the boxes under it take any exact length (`3`, `3:30`, `1:05:00`).
- **Only without music / Only without performers** (3.5.0): videos that have none listed, e.g. to run Find songs on them.
- **Exclude** (3.5.0, top of Filters): leaves out videos with any of the words — a word alone anywhere, or one field:
  `tag:avc title:downbad music:remix performer:luna creator:… description:… codec:…`; `"two words"` together;
  `*` as in the search.
- **Saved searches** (🔖, 3.5.0): **Name this view → Save** keeps the search, filters, exclude and sort under a name
  (with your account; the same name replaces it); pick one to open it, ✕ removes it. While a saved search is open,
  its name shows on the button.
- Search finds videos with **every word** you type, in any order (`alyx star natasha` finds "… Natasha Nice and
  Alyx Star"); put words in "quotes" to need them together as written. Field prefixes search one field: `title:`,
  `creator:`, `tag:`, `performer:`, `description:`, `music:`, `codec:` — the **?** in the search box lists them with examples.
- A word matches **any part** of a word: `tag:avc` finds tags "AVC", "H264-AVC", "avc1". `*` stands for any letters
  inside one tag or name: `tag:4k*` tags starting with 4k, `tag:*remix` ending with remix, `tag:h*vc` "hevc" and
  "h264 avc" (a `*` never runs from one tag into the next). `codec:hevc` finds every HEVC version, `codec:*l5.1*`
  a level.
- **Performer details** (bottom of Filters): cup size, age (from–to), hair, eyes and enhanced / natural breasts —
  from the ThePornDB profiles of performers matched to it. A video matches when **one** of its performers has all of
  the details you picked (cup DD *and* age 25–30 = the same person); performers not on ThePornDB never match. The
  choices list only what your performers have. Smart playlists keep these too.
- **Codecs in Filters** are grouped by default: one AV1, AVC, HEVC… entry that finds all its versions ("AV1
  (Main@L4.0)", "AV1 (Main@L5.1)"…). To pick exact versions, turn off **My Settings → Library → Group codec
  versions**.
- Tags, performers and music that differ only in upper/lower case count as one value (see **Spellings** below).
  Tags and performers are shown with every word capitalized ("Alpha vs beta" shows as "Alpha Vs Beta"; words
  already in capitals, like "PMV", stay so) and in A→Z order (numbers in order: "Part 2" before "Part 10") — on the
  video page, in **Edit details** (also right after you add one) and everywhere else. Music keeps its own writing.
- Click a video to open its page with the player, details and actions (rename, thumbnail, re-encode,
  repair, remove, and any extensions' actions).
- **Rename** changes the title and the names of the video's files, which follow the naming pattern (4.3.0, below;
  by default the download's naming, `<creator> - <date> - <title> [<id>]`, the title shortened when long). A video
  that's playing pauses for the rename and continues from the same moment.
- **File names** (4.3.0, **Server Settings → Download → File names**): build the pattern from the parts — **who made
  it** `{creator}` (all creators: `{creators}`), **upload date** `{date}` (or `{year}`), **title** `{title}`, **first 3
  performers** `{performers}`, **site** `{site}` — with text of your own between them (the title has to be in it), and see an example from your
  library as you type (**Default** puts the original back). The video's id is always added at the end, so two videos
  never get the same name; characters a file name can't have are left out. New downloads, uploads and **Rename** use
  it. **Management → Maintenance → File names** says how many videos aren't named by it and **Rename to the pattern**
  renames them — with their thumbnails, previews, details files and kept originals — as one job on Tasks (it can be
  stopped; nothing is re-encoded or moved to another folder, and videos being re-encoded or repaired wait). Other
  programs that point at the old names (a media server) find them again at their next scan.
- **Thumbnails as WebP** (4.3.0): new thumbnails — downloads, uploads, repairs, **Change thumbnail** — are saved as
  WebP (about a third of a JPEG's size, the same look; at most 1920 px). **Server Settings → Download → Thumbnails as
  WebP** switches it off. **Management → Maintenance → Thumbnails → Convert to WebP** converts the ones you have, as
  one job on Tasks. The thumbnail a **Change thumbnail** replaces is still kept, so **Revert** works.

### The player

![A video's page: the player, the details and related videos](screenshots/video.webp)

Video.js with the app's colours. Hover the speaker for the **volume slider** (1 % steps — drag, or use the mouse wheel over it for fine
control; the value shows above it; videos start at the **starting volume** from **My Settings → Video
page** — 10 % unless you change it — or, if you keep that switched on, at the volume you last set in this browser;
phones play at full volume and use their own buttons); the ⚙ menu has **720p** (below) and the
playback speed, **Download** (saves the video file) and **Search frame** (below); **Loop** sits next to it. While a playlist plays, **⏭** next to play/pause skips to the
next video. In fullscreen the video's title shows at the top along with the controls — while a playlist plays as
`Playlist | Title` (at most two lines; longer ones end in "…").

**Seekbar previews:** point at the seek bar (or drag it on a phone) to see the picture at that moment. Each video gets
small frames every 2 seconds (less often in videos over ~13 minutes, at most 400 per video), made by the server at low
priority: new videos right after they're downloaded or uploaded, any other video the first time it's played (it's
there from the next time), or the whole library at once from **Management → Maintenance → Seekbar previews → Make the
… missing** (one job on Tasks, can be stopped). They're kept in the generated-files folder (`.storyboards`, roughly 0.2–1 MB per
video; by default the cache folder, see *Folders of their own* below), deleted with the video, moved with that folder,
and only in backups that include them (they can be made again).

**Shared scenes** (3.9.0): videos that use the same footage are listed under the video, in **Shares scenes with**,
with roughly how many seconds they have in common and where (click a time to jump there in this video). The list is closed until
clicked (3.13.0); **My Settings → Video page → Shares scenes with** can show it open or hide it. They're found by
comparing the frames of the seekbar previews — nothing is read from the video files again: black, white and nearly
flat frames, the first and last 4 seconds, and frames found in a dozen or more videos (intros, logos, title cards) are
left out, and a match only counts when several frames play in step in both videos. It runs by itself after new
seekbar previews are made, and from **Management → Maintenance → Shared scenes → Find now** (one job on Tasks, can be
stopped — 4.0.0: also in the middle of comparing, which a big library spends most of its time on). Videos without seekbar previews aren't compared. It keeps about 4 KB per video in the database (about
10 MB for 2,500 videos); the first run over a big library takes a few minutes of CPU at low priority, later runs only
read the new videos and take seconds.
Videos with a key frame every few seconds (most PMVs) take a few seconds; others are decoded fully and take longer. After the seek bar is the video's **length**; click it to see the time left
instead (and again to go back). On the video page the keys (Space, ←/→, M, F, …) work anywhere on the page.

On phones and tablets tap the video to show the controls — a big play/pause button sits in the middle while they
show, with **Loop** on its left and **⏭** (next video, while a playlist plays) on its right — and double-tap the left
or right side to skip 10 s.
In fullscreen the sides work differently by default: **swipe up / down on the left for brightness and on the right
for volume** (brightness only changes the video's picture, from 20% to 150% — pages can't change the screen's own
brightness; the volume is the video's own level inside the device's volume, so 100% is whatever the device is set to —
pages can't change the device's volume either; iPhones and iPads don't let pages change even the video's volume, so
use the buttons there). To keep double-tap to
skip in fullscreen: **My Settings → Video page → Sides of the video in fullscreen → Double-tap**. On a phone the
screen turns to suit each video in fullscreen and stays turned while a playlist moves on to a video of the same shape.

**Video frames** (off by default — switch them on in **My Settings → Video page → Frames under the player**): under
the player, a row of pictures from across the video, each with its time — click one to
jump there (the one you're in is highlighted). They're PMVHaven's own timeline frames when the video has them (usually
8); for uploaded videos, videos gone from the site or when those can't be downloaded, 8 are made from the file, one from
the middle of each eighth of the video. **Vertical videos** (3.4.0) get 24 made from the file instead, so the row
is about as tall as a horizontal video's (every third shows its time; point at one for its time); if those can't be
made, the usual 8. Every frame is a small WebP (at most 320 pixels on its long side, bigger ones
are scaled down) in the generated-files folder (`.frames`, about 20–60 KB per video; by default the cache folder), deleted with the
video, moved with that folder. New videos get them right after they're downloaded or uploaded, any other video when its page is opened, or
the whole library at once from **Management → Maintenance → Video frames → Make the … missing** (one job on Tasks;
older videos without saved timeline frames ask PMVHaven for them once). **Redo Frames** (with the video's other buttons,
while the frames are shown; needs Edit details) makes them again **from the video file** (3.4.2) — e.g. when
PMVHaven's are blank or placeholders. Site frames that are all one placeholder picture are never used: the app makes
them from the file instead (3.4.2 also fixes the ones saved before, once, after updating).

**Search frame:** **⚙ → Search frame** pauses the video and looks up the picture on screen on a reverse image search
site, in a new tab — **Google Lens** and **Yandex** by default (with both, you pick one each time). The picture is
uploaded to Google Lens straight from your browser; Yandex refuses an upload straight from a browser, so for Yandex the
app's server uploads it and the tab opens the results. Other sites can be added there with a name, the address the site's upload form sends the
picture to and the form's file field name (with several, you pick one each time). DuckDuckGo has no search by image.
If nothing opens, allow pop-ups for the app in your browser.

**Audio browsers can't play:** some videos carry audio a browser can't play — uncompressed PCM (in some browsers),
AC-3 / E-AC-3, DTS, TrueHD, ALAC, MP2 — and play silent. The app converts such audio to AAC (192 kb/s stereo; the
picture isn't touched, and the file usually gets smaller): right after a video is downloaded (uploads already got this
when they were re-packed), and for videos already in the library with the Scheduler job **Make audio playable**. 3.2.0
adds that job once, to run the first night after updating (02:00) and then switch itself off; **Run now** on the
Scheduler page starts it at once, and it can be added again any time. It changes files, so it doesn't run at the same
time as a duplicate scan or a repair (it waits and tries again 30 minutes later).

**Hover previews are H.264 (3.3.0):** a preview in another format (AV1, VP9, or 10-bit H.264 from the site) is
converted to 8-bit H.264 — quick to play on every device, even with many previews on the library page. The videos
themselves stay as they are (AV1 is fine there). This happens when a preview first plays, right after a download, and
for previews already in the library with the Scheduler job **Make previews H.264**: 3.3.0 adds it once for the first
night after updating (02:30; **Run now** starts it at once). The app uses the computer's graphics card for this
(NVIDIA NVENC, Intel Quick Sync, AMD AMF or Apple VideoToolbox) when one works and a short test shows it's faster than
the processor; otherwise the processor (x264). The log says which on the first conversion ("Preview encoder: …").

**720p (converting while watching):** **⚙ → 720p** (shows On / Off) plays a copy the server converts while you
watch — H.264 at 720p or less, much less data, for watching over a slow connection or VPN. Seeking works as usual
(after a jump the picture needs a few seconds). Your choice is remembered in this browser until you switch it off again.
A video your browser can't play (e.g. HEVC or AV1 in a browser without them) switches to this by itself, with a
message. Nothing is saved on the server: the pieces are deleted when playback stops. The admin sets it up in
**Server Settings → Re-encode → Converting while watching**: on/off, the largest size (720p or 480p), how much of the
CPU each conversion may use (default 50% of the cores, at low priority) and how many videos may be converted at once
(default 2, one per person). FFmpeg pauses itself when it's about a minute ahead of the viewer, so a paused video
uses no CPU; a conversion nobody watches for 20 minutes ends. Each conversion shows on **Tasks** while it runs.
While converting is switched off there, the ⚙ menu doesn't offer 720p (4.0.0); a video the browser can't play still
says so.

**Continue where you left off:** the app remembers where you stopped in each video (for your account, so it follows
you to other devices) and starts there next time, with a **Start over** button at the top of the player for a few
seconds. Videos watched to the end (95 %+) start from the beginning. Thumbnails show how far you got as a thin red
line along the bottom. Both can be switched off in **My Settings → Video page**. Nobody else sees your places.

**Panic keys** (keyboard; off until set): in **My Settings → Video page → Panic keys**, press **Set keys**, then press
the keys you want together (up to 3, e.g. **A + D**) and let go. The app shows the keys it detected — **Use these keys**
saves them, **Try again** records again (some keyboards don't report certain keys pressed together). From then on,
pressing them **all at once** (not one after the other) anywhere in the app stops playback at
once (the mini-player too, fullscreen ends) and switches to an ordinary-looking article page — one of five (baking,
houseplants, hiking, home desk, groceries) from invented lifestyle sites, with a few made-up everyday ads, the
article's own tab title and icon, a casual address (`/read/…`), dark or light to match your theme, and a different
one each time. Nothing on it does anything; the browser's **Back** button returns to the app. The chosen keys **belong to this site**, like YouTube's shortcuts: here, outside
text fields, the browser doesn't act on them (e.g. Firefox's "search for text when you start typing" can't swallow
the second key any more); with another Ctrl / Alt / Shift / ⌘ held (Ctrl + F…) they still reach the browser, and
other sites aren't affected. A key that is also a player shortcut (Space, K, J, L, F, M, C, I, arrows, 0–9…) stops
working as that shortcut — the window says so before you confirm. While you type in a text field only keys that
include Ctrl, Alt or ⌘ / Win count, so typing can't set it off.

**A-B repeat** (off by default — turn it on in **My Settings → Video page → A-B repeat**): an **A-B** button in the
player plays one part of a video over and over. Click it at the start of the part (A), again at the end (B); it then
jumps back to A every time it reaches B. A third click stops it. It also stops when another video opens; while it
repeats, a playlist doesn't move on.

### Keep watching while you browse (mini-player)
Leave a video page while the video plays and it carries on in a small player in the bottom-right corner, so you
can browse the library, playlists or settings. Click its title or ⤢ to go back to the video page (it keeps
playing), ✕ to stop it. Opening another video replaces it. Leaving a page whose video is paused just stops it.
While the mini-player is open, keys like Space and the arrows work for the page, not the video (click the player
first to use them there). It has its own volume slider (hover the speaker). On a phone held upright it's about
half the screen wide. Don't want it? **Settings → Video page → Mini-player** off: leaving a video page then stops the
video.
- **Move it:** drag its bar anywhere on the screen; the spot is remembered in this browser. Double-click the empty
  part of the bar to put it back in the corner.
- **Reloading the tab** brings it back (with its playlist), paused at the same moment. Reloading a video page
  continues from where you were, paused.

### Playlists

![Playlists: Favorites, your own and a smart playlist](screenshots/playlists.webp)

**Playlists** (sidebar) are for everyone, not just the admin.
- **Favorites:** everyone has a built-in **Favorites** playlist, always listed first. Press **♥ Add to Favorites**
  on a video's page (again to remove it). It can't be deleted or renamed, and it's always private: nobody else sees
  it, the admin included.
- **Add a video:** ⋮ menu or the video page → **Add to playlist…** — the playlists it's in show as chips (× takes
  it out); type to find another of yours and pick it. Below that, **New playlist with this video**.
- **Add from the playlist page:** **Add videos** opens a search over the library (the same search, with
  `performer:` etc.); **Add** puts a result at the end of the playlist.
- **Add a whole view:** in the library, set up the search / filters you want and press **Playlist** next to the
  filters. **Add** puts every matching video (all pages, not just the one you see) into a playlist.
- **Smart playlists:** in the same dialog, **Smart playlist → Save** keeps the *filter* instead of a fixed list —
  new videos that match (e.g. a performer's new downloads) appear by themselves. To change its filter, set up the
  library view again and choose **Replace the filter of …**.
- **Private or public:** private playlists are only yours; public ones can be seen and played by every user of
  the app, but only you (or the admin) can change them.
- **On the Playlists page** (3.17.0): each playlist shows how many videos it has and how long they run together;
  **▶** plays it right there — in its order or shuffled, as set in **My Settings → Video page → Playing a playlist**
  — and **⋮** has Play in order, Play shuffled, Open, and (if it's yours) Edit name and details…, Cover… and Delete.
- **Names:** each of your playlists has its own name (case and spaces don't count, smart or not, private or
  public). Making one with a name you already use asks whether to open that one instead; adding videos to a new
  playlist with a taken name asks whether to add them to the existing one or pick another name.
- **Playing:** **Play all** or **Shuffle** on a playlist, or click any video in it to start there. The video page
  then shows the playlist beside the player with **Previous / Next** (the player itself has **⏭** too), **Shuffle**, **Repeat** (start over after
  the last video) and **Autoplay** (play the next one when a video ends — in fullscreen it stays fullscreen). It
  keeps going in the mini-player too.
  While a playlist plays, the player's own Loop button is off — use Repeat. Opening a video that isn't in the
  playlist ends the playlist. **⌄** on the playlist beside the player folds it to its buttons and the next video's
  title (remembered), and **×** on a row takes that video out of the playlist (your own normal playlists).
  - **Stuck playback** (3.17.0): when a playing video's time hasn't moved for 12 seconds (the spinning wheel), the
    player loads it again where it was — twice at most; then a playlist goes on to the next video (else it stops
    with a message). The browser's console (F12) notes each time.
- **Views:** list or grid (the buttons on the right, remembered per browser), with the same details as the
  library (3.17.0): creators (and "uploaded by" when the uploader is someone else), performers and tags — click one to
  see those videos in the library. Each video has the full ⋮ menu plus **Play from here**, and **×** removes it from
  the playlist (it stays in the library).
- **Cover:** a playlist's picture is a collage of 4 videos picked at random from it (3.17.0; it was its first 4). On the playlist page, **Cover…** (if you can
  change the playlist) picks one of its videos' covers instead, or your own picture (converted to WebP, kept in
  `data/playlist_covers` and in every backup); **Collage** goes back.
- **Order:** drag the ⠿ handle (or a grid tile), or use ↑ / ↓ in the list. Removing a video from the library takes it out of every playlist; a duplicate removed on the
  Duplicates page is replaced by the copy you kept.

### Performers

![Performers](screenshots/performers.webp)

Click a performer on a video's page to open their profile. With an API key for ThePornDB, FansDB, StashDB or PMVStash
(**Server Settings → Credentials** — any of them, all are treated the same since 3.17.0; PMVStash since 3.17.7), the
profile shows:
- photo, age, details, bio and aliases;
- similar performers you have, and all their videos (**Videos in the library** opens them in the library).

**♥ Add to favourites** (3.5.0, on the performer's page) makes them one of *your* favourite performers (each person
has their own): their badges get a ♥, and **Library → sort Favourite performers** puts their videos first or last. All
their names in the library count. **Gender** (3.5.0): the badge colour comes from the ThePornDB profile; for someone not
on ThePornDB, **Gender: Female / Male / Trans** on their page sets it (and the placeholder picture). Until then the
badges are grey and the placeholder is a neutral one — matching the name to ThePornDB fills it in.

How it works:
- **Matching** (3.17.0: ThePornDB, FansDB and StashDB the same way; 3.17.7: PMVStash too): each performer name is looked up once on every
  site you have an API key for, and the links are kept. Not everyone is on every site — a performer counts as
  **matched** when any site has them (Performers page: **Everyone / Matched / Not matched**).
  - Clear matches (one profile with exactly that name or alias) link by themselves when the **Match & refresh
    performers** job runs (a System job on the Scheduler page, daily at 05:00 by default). **Match now** in
    Management → Maintenance → Performers runs it straight away; **Retry not found** looks up the names no site had.
  - Names that could be several people are listed per site in **Management → Maintenance → Performers** (**To review
    on …**). **Pick** shows the candidates and a search of that site; **This is the one** links it; **Not on …** leaves
    the name alone on that site. Point at a candidate's photo to see it bigger (3.17.1; on a phone, hold it).
  - **Profiles on the sites** on a performer's page: one row per site (in the order set in **Server Settings →
    Performers → Order of the sites**) with what's linked — **Refresh** (read it again), **Wrong person?** (pick another),
    **Unlink** — or **Find…** / **Pick…** when it isn't. **Unlink** leaves the name alone on that site from then on, so
    the daily job doesn't link it again; a pick by hand does.
  - 3.17.6: when the name isn't linked on two or more sites, the box on top of the rows searches them all at once;
    each site's results open under its row. In every picker the search box stays above the results.
- **Aliases:** names ThePornDB lists as aliases of the same person (e.g. "Luna P" for Luna Prism) are treated as
  that performer. With **Server Settings → Performers → merge aliases** on, they're shown under the main name
  everywhere.
  - If a name was merged wrongly, open the profile and use **Someone else — split off** next to it. It's never merged
    into that profile again.
  - **Wrong person?** (any site) picks a different profile.
- **Not too fast:** the app sends ThePornDB at most one request a second. If ThePornDB still says "too many
  requests", the app waits as long as it asks, retries, and stays slower until it restarts.
- **Refreshing:** profiles and photos are kept locally — the photos in the app's `data/performers` folder (before 3.2.0 they
  were in the cache folder; the app moves them by itself), backed up along with the thumbnails. The same job refreshes each profile every 30 days (Server
  settings → Performers).
- **Folders of their own** (3.12.0, **Server Settings → Download**): **Performer photos from the sites**, **Your own
  performer photos** and **Generated files** (seekbar previews, video frames, the pieces of a conversion for
  watching; by default inside the cache folder) can each have a folder of their own — on another drive, say. **Change
  folder** checks the new one (not one of the app's other folders, not inside the old one; for photos, empty) and saves
  it first, so new files already go there; with **Move what's there** the files follow as a job on Tasks. A file
  that's already in the new folder is never overwritten — the one in the old folder stays where it was.
  **Backups** (3.16.0) is there too: where backups go (scheduled ones, and the Backups page unless you pick another
  place there). Moving takes only backup files; the old folder stays listed on the Backups page, with whatever is left
  in it. Folder paths must be full paths (`G:\PMV\backups`, `/srv/backups`).
- **Photos as WebP:** photos are saved as WebP (quality 80, at most 1600 pixels on the long side), usually a
  third to two thirds smaller than the JPEG/PNG ThePornDB sends. Photos saved before 2.15.0: **Maintenance →
  Performers → Convert photos to WebP** converts them all once (in the background, on Tasks; it can be stopped
  and run again later — finished ones stay converted). Its result says how much space it freed.
- **Photos** on the profile change by themselves every few seconds; to look through them yourself use the
  arrows on the sides, drag or swipe sideways, the dots, or ←/→ after clicking the photo. "2 / 5" shows where you are.
  Once you've moved by hand, they stop changing by themselves until you leave the page (3.14.1).
- **Performers page** (sidebar → Performers): everyone in your videos, one card per person (names linked to the same
  ThePornDB profile together). Performers matched to a profile (3.17.0: on any of ThePornDB, FansDB, StashDB — hover a
  card to see which) always come first, then the others under "Not matched" with a grey placeholder (a neutral one until a gender is set; on their page **Gender: Female / Male / Trans** sets it,
  for people with the Performers permission). Find by name, sort by number of videos, name or **Favourites** (yours
  first, then most videos; the arrow button puts them last), either way (the arrow button), or show only one group —
  **Everyone / Matched / Not matched**, or **♥ Favourites** for only your favourite performers (♥ before their names). The choice is remembered in this browser.
  The list comes in **pages** (3.14.0; it used to grow with **Show more**): page numbers above and below the cards,
  **Per page** (60, 120, 240 or 480; default 120, remembered for you) at the bottom. The page and the search are in the
  address (`/performers?page=3&q=aurora`), so **Back** from a performer's page returns to the same page.
  **Filters** narrows it by what ThePornDB says about them: gender, nationality, ethnicity, hair, eyes, cup size
  (several values each), age, height (cm) and weight (kg) ranges, and still active / enhanced breasts / tattoos /
  piercings (yes or no). Only details someone has are offered; while a detail is filtered on, performers without it are
  hidden. The number on the button counts the filters in use; **Clear filters** removes them.
- **Photos per performer:** up to 10 from the sites (3.14.0: ThePornDB, FansDB and StashDB together), plus one of
  your own. A performer not on ThePornDB (3.9.0) can have up to 30 of your own (up to 10 of them from FansDB /
  StashDB). Each photo shows where it came from in its top corner: the site's own icon (fetched from the site once and
  kept in `data/site_icons`; its name when the site has none). Photos you added have no badge.
- **Choose photos** (3.15.0, on a performer's page, people with the Performers permission): every photo ThePornDB,
  FansDB, StashDB and Babepedia have for them, with what the app thought of each (**Landscape**, **Same as another**,
  **Two or more faces**). Click photos to choose up to 10, in the order to show them (arrows move one earlier / later);
  click a chosen one (or its pencil) to set **the part shown**: drag the 2:3 frame, change its size with the slider or
  the mouse wheel (arrow keys and + / − work too) — a landscape photo can be used this way. **Save** makes them the
  performer's site photos (cropped, saved as WebP in your own-photos folder, so they're in every backup) and from then
  on the app leaves that performer's photos alone; the photos it had chosen by itself are deleted (3.16.0). The button
  then reads **Photos chosen by you**; **Back to automatic** in it removes your choice and the app gets its own photos
  again (on Tasks: **Getting the photos of …**). Your own photos stay as they are. A chosen photo whose file is
  missing (e.g. a backup restored without photos) is made again from its address by the photo check. The pictures
  shown while choosing are kept only while the window is open (in a hidden folder of the cache, deleted when you
  close it; anything left is removed at the next start). Babepedia's photos are never kept for Faces: only each
  face's numbers are.
- **The sites link each other** (3.15.0): a ThePornDB profile often lists the performer's StashDB / FansDB page, and
  those list ThePornDB's (and sometimes Babepedia's). Whenever a performer is linked, with the daily job and at start,
  the app follows those links: the FansDB / StashDB page is linked (when its API key is set), a name not on ThePornDB is
  linked to the ThePornDB profile the address leads to, and a Babepedia page is linked. Your decisions stay: a site you
  unlinked isn't linked again by itself (linking it by hand is), nor a name you left without a ThePornDB profile, nor
  a profile you split a name off. It's **Linking the sites to each other** on Tasks (3.15.1: progress, Stop) — 3.17.3:
  only for performers with a link left to make (it no longer walks every performer at each start), and a link that
  couldn't be made is tried again a week later (**Check the sites' links now** tries them all again); it only
  links — the new links' photos come with **Checking performer photos** right after. **Check the sites' links now**
  (Management → Maintenance → Performers) runs it, the Babepedia pages due and the photo check on request. A Babepedia
  page that the sites list but that isn't linked shows in the performer's Babepedia panel with **Link it**.
- **Babepedia** (3.15.0; the **Link Babepedia… / Babepedia link…** button on a performer's page): Babepedia has no API, so for a
  performer linked to their Babepedia page (pasted there, or linked by itself as above) the app reads **that public
  page and its galleries** — nothing else, without signing in, one page every few seconds, obeying its robots.txt.
  It uses the profile photos, the photos users uploaded and the galleries in which only this performer appears: all
  of them for Faces and Choose photos, and the portrait ones to fill up to 10 photos after the other sites. If
  Babepedia asks for a browser check, the app doesn't try to get past it: the panel (and a **!** on the Babepedia
  button) says "Babepedia didn't answer (it asked for a browser check)", and it's tried again a day later. **Read
  again** reads it now; **Unlink** removes the link and the photos it added to a ThePornDB profile. Pages are read
  again every 30 days. Reading shows on Tasks (**Reading Babepedia pages**, or **Reading the Babepedia page of …** right after
  you link one).
- **Waiting for the sites** (3.9.0, Server Settings → Performers): how long to wait for an answer (**Wait for the
  sites**, 60 s by default, 10–600; ThePornDB, FansDB and StashDB) and how many more tries after no answer (**Tries after
  no answer**, 2 by default, 0–5). Raise them if a site is slow for you; each try that gets no answer is logged.
- **Order of the sites** (3.17.0, Server Settings → Performers): when the sites disagree on a detail and no answer has a
  majority, the first site wins; their photos are shown (and fetched) in this order, up to 10 together. Default:
  ThePornDB, FansDB, StashDB.
- **Details typed in** (3.9.0): for a performer not on ThePornDB — often amateurs — **Edit details** on their page
  (people with the Performers permission): other names, birthday, birthplace, nationality, ethnicity, hair, eyes, height
  (cm), weight (kg), measurements, cup size, enhanced, tattoos, piercings, active from/until, a bio, and links to their
  pages (OnlyFans, Fansly, Instagram, X, a website… up to 20, each with an optional name). They show like a ThePornDB
  profile's, count for the Performers page's filters, and are kept in the database (so in every backup).
- **Photo from a link** (3.9.0): on the photos panel, paste the address of a picture and **Add from link**. The server
  fetches it with care: only http/https on the usual ports, only addresses on the public internet (nothing on your own
  network or the server itself, checked again after every redirect, at most 3), pictures only, 30 MB at most, 20 seconds
  at most; then it's converted to WebP like an uploaded one. Several files can be picked or dropped at once.
- **FansDB / StashDB** (3.9.0; matched by name like ThePornDB since 3.17.0): each needs its own API key, and has its
  own address, under **Server Settings → Credentials**. Linking a name: for a performer not on ThePornDB the profile's
  details fill what nobody typed in (what was typed in is kept), its links are added, its gender sets the placeholder,
  and its photos are saved (3.14.0: by the photo rules below, up to 10 from the sites); for a ThePornDB profile its
  page and links are added, and it votes on the details. The site's button then opens their page there;
  **Refresh** fetches it again (fills only what's still empty), **Unlink** forgets the link (what was copied stays).
  **Match & refresh performers** looks every name up once on each site that has a key (one exact match is linked,
  several go to the review list, none is "not found"); later runs only look up new names. The first pass over a big
  library can take hours: the app waits 1 second between two requests to the same site. Since 3.17.3 both sites
  are looked up at the same time over one kept-open connection each, about twice as fast. Stopping it on Tasks
  loses nothing: each name's answer is saved at once, and the next run carries on. Linked profiles older than the refresh time are read
  again 25 per request (3.17.3).
  Links are read again every 30 days, like ThePornDB's.
- **What a run does** (3.17.6): the job works on what changed, not on the whole library. Names are looked up once
  (a name new in the library is looked up at the next run); profiles are read again when they're older than the
  refresh time — the oldest first, at most about twice a day's share a run (all of a site's profiles once per refresh
  time; 25 at least), so profiles matched together on the first pass are spread over the following runs instead of
  all being read again on the same day each month. A ThePornDB profile read again whose photos are listed the same
  way doesn't get its photos checked again. Photos are checked for the performers that need it (a photo not tried
  yet, new photo rules, a chosen photo to make again), and faces learnt only from site photos not read yet.
- **Video counts** on the Performers page (3.17.6) are the videos the performer's page lists: names that show as
  theirs count too (a name fix remembered in Management → Names, an alias with alias merging on), each video once.
- **Connections** (3.9.0; called The Wall until 4.0.1; in the sidebar since 3.9.2, also Performers page → **Connections**, or **In Connections** on a
  performer's page): who appears with whom, as a graph you can turn in 3D. The flat 2D view is off unless you turn on
  **My Settings → Connections → 2D view** (3.14.0); a browser that can't draw 3D still shows it flat. Each dot is a performer (coloured by gender); a line joins two who share videos — thicker for more;
  **Shared videos at least** hides the weaker lines. Click a performer to put them in the middle with every video
  they're in (their thumbnails); the panel lists who they're **Most often with**. Tick **Also who they're with** to add
  the other performers of those videos. With a mouse, pointing at a video plays its preview (muted, like the library);
  click it to see it in the panel and open it. Only performers someone matched or filled in are on it: linked to
  ThePornDB, FansDB or StashDB, or with details, photos or a gender set on their page. The **?** button shows how to
  use it (it opens by itself the first time).
  - **Performers / Tags** (3.14.0, at the top): what the dots are. In **Tags**, each tag is its name on a yellow label
    (bigger for more videos), a line joins two tags that are on the same videos, and clicking a tag puts it in the
    middle with its videos; **Also their other tags** adds the other tags of those videos, the panel lists the tags
    it's **Most often together with**, and **In the library** opens the library with that tag. Random works the same
    way. Tags on most videos (like "PMV") would join everything, so tags on more than half of the videos are left out
    and listed in the panel under **Left out**; tags on fewer than 3 videos are left out too (**My Settings → Connections
    → Tags**). To keep the lines readable, **Shared videos at least** starts high enough for about 2,500 lines in a
    big library. The address remembers the mode and the tag (`/wall?by=tags&tag=Cosplay`).
  - Moving around: dragging always moves the view, never a dot. In 3D, drag turns it in any direction, all the way
    round; right-drag, middle-drag, Shift + drag or two fingers moves it (two fingers also pinch-zoom). Since 3.9.3 the
    movement flows smoothly however slowly you drag and glides on after you let go (**Glide**, 0 stops at once). In 2D,
    drag moves it. A sideways scroll (touchpad, tilt wheel) moves it sideways.
  - **Arrow keys** (3.9.2, held down) — **My Settings → Connections → Arrow keys**: **Fly** (default since 3.9.3: ↑ ↓
    forward and back like the mouse wheel, ← → sideways), **Slide** (all four directions) or **Turn** (3D). Shift gives
    turning (or sliding, when set to Turn).
  - Zoom (3.9.2): the mouse wheel zooms 1 % a step (hold Shift for 5 %), smoothly and towards the mouse in 2D; a pinch
    works on phones; **+** / **−** on the keyboard zoom five steps, **0** shows everything. The bar has **−**, a zoom
    slider, **+**, the zoom in % (100 % = everything fits) and **Fit**.
  - **Random** (3.9.1 as "Pick for me", renamed 3.9.4; when a performer is in the middle): opens one of their videos —
    by default any of them at random; or One I haven't watched, One of my Favorites, The one I watch most, Highest
    rated, Most viewed / Most liked on the site, Newest in the library (**My Settings → Connections → Random picks**).
    Pressing it again gives another one (the ranked ways go down the list). If none fits (e.g. you've watched them
    all), it picks at random and says so. Before opening it, the picked video lights up with a pulsing glow, the view
    flies to it and zooms in until it fills the view, and the picture grows into the video page's player (3.9.4; it
    no longer hops between other videos first); a click, Esc or **Skip** opens the video at once. **Show the way
    there** and **How long it takes** (2–12 s) are in the same settings; it's skipped when your system asks for
    reduced motion.
  - Clicking a video (3.9.3) shows it in the side panel: a preview when you point at the picture, the title, its
    creators, **Open the video** / **New tab**, and its details — length, quality, file size, codec, rating, views,
    likes, uploaded, added, your plays (and how much you watched), tags, music and description (pick which in **My
    Settings → Connections → Details in the side panel**) — then its performers. **Double-click** (same tab) can open the
    video here or in a new tab (a performer: their profile); by default it does nothing more.
  - The hover preview (3.9.3) plays right on the picture, at its size, when the picture is shown bigger than the
    preview size (**As big as the picture**); smaller pictures get a card next to the pointer. The title and creator
    are written on the video (3.9.4; **Title: Under the video** puts them below it instead).
  - **My Settings → Connections** (3.9.2) sets nearly all of it, per person: what it starts with (3.14.0: the one used
    last / performers / tags), the 2D view (off by default since 3.14.0) and what it opens in (last view / 3D / 2D), the
    starting zoom, the side panel, the tags left out (on more than N % of the videos, default 50 %; on fewer than N
    videos, default 3), the starting **Shared videos at least** (Auto: 1, or 2 in a very large library) and
    **Also who they're with**, how many videos come around a performer (50–1000, default 300); zoom per wheel step
    (1–20 %), turning and moving speed (100 % = the pictures follow the pointer), glide (0 stops at once), what the
    arrow keys do and their speed; double-click; details in the side panel; size of dots and pictures, picture
    detail (128 / 256 / 512 px — sharper is heavier), line strength, video titles in 2D (when zoomed in / always /
    never) and background (theme or black); hover previews on/off, the wait before one plays and its size; and what
    Random picks, its animation on/off and length (2–12 s). **Reset this tab** puts them back.
  The graph library (three.js) loads only on this page; pictures are drawn from small copies, so hundreds of
  thumbnails stay smooth.
- **ThePornDB, FansDB and StashDB together** (3.12.0; 3.14.0): a performer on ThePornDB can also be linked to FansDB
  and StashDB (**Profiles on the sites** on the profile).
  - **Photos:** in the order of the sites (ThePornDB's first by default, then FansDB's, then StashDB's), until there are 10 (ThePornDB's are looked for
    among its main image and up to 30 posters). Only **portrait** and (3.17.1) **square** photos are kept (the frame is
    2:3: a landscape one would sit in it with wide bands; a square one is shown whole, with narrow bands — FansDB and
    StashDB often have a single 400 × 400 photo). A landscape photo is recognised from its first bytes and left out
    before it's converted or saved (3.17.4). A photo that is one already shown — from any site, or one of your own — is
    left out: the same photo at another size or quality, and (3.14.1) the same photo cropped, zoomed in or shifted
    (found by matching points between the two and comparing the pixels where they overlap; another photo from the same
    shoot, where the person moved, isn't the same). When the face models are there (Management → Faces), a photo with
    two or more faces of about the same size is left out too, so a performer's faces for Faces are theirs; a photo
    where no face is found is kept. What was decided about each photo is remembered, so it isn't downloaded again (a
    download that failed is tried again after a week). 3.17.16: the check also remembers each saved photo's size and
    fingerprint and which photos it already compared, so checking a performer again reads and compares only what's new
    (it used to read every kept photo again: about a second per performer, now next to nothing). Photos fetched from the
    same site one after another share one connection, with the same safety checks for every photo. **Unlink** removes the photos that link saved, nothing else.
  - **The first start of 3.14.0** (and again of 3.14.1, for crops; faces aren't counted again) checks every
    performer's site photos once (**Checking performer photos** on
    Tasks, can be stopped; it carries on at the next start): landscape and square photos, duplicates and photos with
    two faces are removed, and the gaps are filled from the sites' other photos. Photos you added yourself are never
    removed by this. Later, **Match & refresh performers** fills gaps (e.g. after a site link). The first start of
    3.17.1 checks them once more and looks again at the photos left out as not portrait, keeping the square ones. At
    other starts it runs only for performers with something to do: not checked by the current rules yet (also when a
    check was stopped or the app closed halfway -- it carries on), site photos not tried yet (new links, or a failed
    download's week is over), or a chosen photo whose file is missing (one that can't be downloaded waits a week). Its
    summary on Tasks counts each reason; the log names the performers.
  - **Details:** when two or three sites are linked, each detail shows what most of them say — birthday, died,
    ethnicity, hair, eyes, height, measurements, cup size, enhanced, tattoos, piercings, career start and end — e.g.
    "34H-27-42" from two sites wins over "34H-42-27" from one, "H" over "34H". A tie goes to ThePornDB, then FansDB.
    "Other" / "Unknown" doesn't count as an answer. Heights within 2 cm count as the same (5'5" = 165 cm); tattoos and
    piercings by whether there are any. Gender and nationality aren't voted on (ThePornDB's, else the first site's).
    What only one site gives fills the gaps. The Performers page's filters use the same values. (3.12.0's side-by-side
    **The sites compared** table is gone.)
- **Recognised by face** (3.12.0): videos where the performer's face was found and approved (Management → Faces),
  which don't list them in their details.
- **Your own photo:** on a performer's profile, **Add your photo** (people with the Performers permission) adds a picture
  from your computer next to ThePornDB's — pick it or drop it on the panel; **Replace photo** swaps it (after asking). It's converted to WebP like the
  others (JPEG, PNG, WebP, GIF, BMP, TIFF; 30 MB at most; iPhone HEIC isn't readable — export it as JPEG). **Show
  first** makes one the main photo (also on similar-performer cards); **Unset first** puts ThePornDB's first again.
  They're kept when the profile refreshes, saved in the app's `data/performer_photos` folder, and included in every
  backup (they can't be downloaded again). Performers not on ThePornDB can have photos too (the first one replaces
  their placeholder); if they're matched to ThePornDB later, their photos move to the profile.

### Not a performer, merging performers (3.17.8)

- **Not a performer**: on the Performers page, ⋮ on a performer not matched to any site → **Not a performer — remove
  from all videos**. For a name that was tagged by mistake (a singer, say): it's taken off every video, and stays off
  whatever brings it again (a new download, a sync, Repair / update, PMVStash). **Management → Names → Removed**
  lists them (3.17.16: **Remove** there does the same for any tag, performer or music name); **Put back** lets the name come again and returns it to the videos it was taken off.
- **Merge into…** on a performer's page (with the Names permission): for someone you already have under another name.
  Pick the performer (matched ones first): every name of this one becomes theirs in every video, and is remembered for
  videos that come later (it's the merge of Management → Names with **Remember** on; **Remembered fixes** there shows
  it, and **Forget** stops it for later videos).

### PMVStash (3.17.7)

[PMVStash](https://pmvstash.org) is a stash-box for PMVs (like StashDB / FansDB, but for PMVs). With its API key in
**Server Settings → Credentials → PMVStash**, your videos are matched with its scenes — handy for videos PMVHaven
removed — and PMVStash is a performer site like the others (above).

- **Matched by itself** only two ways: the video's **PMVHaven link** (every PMVStash scene links its PMVHaven page), or
  its **perceptual hash** (PMVHaven's own, which is StashBox-compatible; after a re-encode the app's own hash is tried
  too) when exactly one scene is within 8 bits and the lengths agree (2 s, or 2 % for long videos).
- **To review** (Management → Maintenance → PMVStash, and the video's page): two scenes fit, the link and the hash point
  at different scenes, the scene links another PMVHaven video, or the hash fits but the length doesn't. Pick **This is
  the one**, or **None of these**.
- **Not exact**: a match whose hash differs a little or whose length differs by more than a second is applied, and you
  get one notification per run. Check them in **Maintenance → PMVStash**: **Looks right** or **Undo**. The notification
  is marked resolved once every one is looked at.
- **What a match adds**: the scene's **tags and performers** are added to the video's own (shown with a dashed border on
  the video's page). A tag or performer you take off by hand (**Edit details**, bulk edit) is never added again, even
  when the scene is read again. An empty title, date, description or creator is filled; nothing you or PMVHaven gave is
  replaced. The scene's performers are linked to their PMVStash profiles by id — also people who are only on PMVStash.
- **Undo match** takes the scene's tags and performers off again and leaves the video alone (that scene is never
  matched with it again). Picking a scene by hand always works.
- **By hand** (the video's page → **PMVStash**): **Find by title or scene address** — results with their length, the
  closest to the video's first, and the hash difference when known; or paste a PMVStash scene address. **Look up now**
  tries the link and hash right away.
- **When**: the System job **Match videos with PMVStash** (Scheduler, daily at 05:37) looks up videos not matched yet,
  the ones not found again after 14 days, and reads matched scenes again after the performers' **Refresh after** days (a
  share of them each run). **Match now** / **Look again** (also the not found and to review ones) in Maintenance.
- **Prefer PMVStash's details** (3.17.10, **Server Settings → PMVStash → PMVStash's details**; 4.3.0 gave PMVStash
  its own tab): tick title,
  description, upload date and/or creator to use the matched scene's instead of PMVHaven's on every matched video —
  matches picked by you, exact ones, and ones you marked **Looks right** (a near match changes nothing until then).
  Your own edits still win, a sync with PMVHaven doesn't undo it, and **Undo match** puts PMVHaven's back. Changing the
  setting updates the matched videos in the background. The Upload page shows the same choice per upload (**Use
  PMVStash's:**); a value you pick as yours there stays yours.
- **Thumbnail**: a video downloaded from PMVHaven keeps PMVHaven's. One that isn't from PMVHaven (an upload) gets the
  matched scene's cover, on the same terms, unless you picked or uploaded a thumbnail yourself; **Undo match** brings its
  own back. **Change thumbnail → Use the PMVStash cover** (and the upload's thumbnail step) uses it by hand.
- **Library filter**: Filters → **On PMVStash**: matched with a scene / not matched.
- **Sending to PMVStash** (4.2.0) — always by hand, only admins, and only after **Server Settings → PMVStash →
  Sending by hand → Allow sending to PMVStash** is on. It uses the PMVStash API key, so it's your PMVStash account
  that sends.
  - **Submit to PMVStash…** (a video's PMVStash section when it isn't matched, and the **Not found** list in
    Maintenance → PMVStash, one video at a time) first looks PMVStash up again — by perceptual hash, PMVHaven link and
    title. A scene that may already be this video is shown first: **This is the one** links it instead; **None of
    these — make a draft** goes on.
  - The draft, for review, with a tick on every part: title, date, details (the description and the music list —
    PMVStash has no music field; edit the text freely), the PMVHaven address, the studio (the creator; ✓ when PMVStash
    knows it), each performer — **linked on PMVStash** (linked here), **found on PMVStash by name** (exactly that
    name or alias), **several on PMVStash** or **not on PMVStash** (with their ThePornDB profile when there is one) —
    each tag, the cover (the video's thumbnail) and the fingerprints: the perceptual hash, OSHash (reads 128 KB of the
    file) and MD5 (reads the whole file), with the video's length. Performers and tags without a PMVStash id go by name.
  - **Submit draft** sends it and opens it on PMVStash (or only shows its link — a setting), where you finish it —
    performers and tags it couldn't match — and submit it; unfinished drafts expire (on StashDB after 24 hours). The
    video then says when the draft was sent, by whom, and links it. Once the scene is approved, the daily match links
    the video.
  - A matched video: **Send my fingerprints…** adds your file's fingerprints and length to its scene, so others with
    the same file can match it.
  - **Suggest an edit…** (4.3.0, a matched video's PMVStash section): compares the video with its scene and lists
    what the video has that the scene doesn't — performers and tags PMVStash knows (exactly that name or alias),
    the PMVHaven address, the studio, and a title, date, description or length that differ (each with what the scene
    has now). Untick what shouldn't go, add a **note for the voters**, then **Suggest N changes**: it's an edit on
    PMVStash that other users vote on (and opens there, or only shows its link — the same setting as drafts). Only what
    you tick changes; the scene's other performers, tags and addresses stay. Names PMVStash doesn't have are listed but
    left out. Once the edit is accepted, the next matching run brings the changes here. The video then says when an
    edit was suggested and by whom.
  - The settings pick what the review starts with ticked (description, music, cover, address, tags, performers
    PMVStash doesn't know, each kind of fingerprint) and whether the draft opens in a new tab. Drafts and edits are
    never sent on their own.
- **Fingerprints by themselves** (4.3.0, **Server Settings → PMVStash → Send fingerprints of sure matches by
  themselves**, off by default): after each matching run, every video matched for sure (picked by you, exact, or
  marked **Looks right**) sends its perceptual hash and OSHash — never MD5 — to its scene, once per video and scene
  (up to 300 a run). It works without **Allow sending to PMVStash**, and the run's summary says how many were sent.
- **Uploading with a PMVStash scene** (3.17.9): on the Upload page, **From a link** / **Link + my details** take a
  PMVStash scene address instead of the PMVHaven link, or as well. A scene that links a PMVHaven video still there brings
  that video's details too; a PMV that isn't on PMVHaven is added as your own video with the scene's title, studio
  (creator), date and description (or yours: differences are shown before the upload starts). The video is matched with
  the scene either way, like a pick on its page. Two links that aren't the same video, or a scene already matched with a
  library video, are refused. With only a PMVHaven link, the new video is looked up on PMVStash right after.

### Currently Playing
**Currently Playing** (sidebar) shows the videos being played right now, by anyone — a way to find what others are
enjoying. It updates by itself: a video appears when someone starts it and goes when they pause, finish or close the
tab (or after about 90 seconds without word from their player). It shows **only the videos**: never who is watching,
where they are in the video or since when; the same video played by two people shows once. Click one to watch it too.
It needs the **Currently Playing** permission (under *Watching*). New installs give it to the *user* role; on an
existing install the admin ticks it in **Users → Roles → user** (or for a group / person).
4.5.0: the sidebar's **Currently Playing** shows a green badge with how many videos are playing (the Android app's
menu too). Radar videos played from the Radar (in the browser or the app) count and show too, marked **Radar**, for
people who may see the Radar; a click opens the video on PMVHaven. Videos played from the app's downloads count as well.

### Mosaic view (4.0.0)

![The mosaic view](screenshots/poster-wall.webp)

**Mosaic** in the sidebar (or the last button of the library's layout switch) shows the library as an endless
wall of posters that goes on in every direction, the same videos repeating. From the library it takes the search,
filters and sort you have; on the wall itself **Filters** (or **F**) and the search box change them, and **🔀**
shuffles. **Drag** (or swipe) to move it and let go to fling it, or scroll with the wheel: it glides on and slows down
until it stops, wherever that is (4.1.0). The poster **under the mouse** is picked — its title is at the bottom, and
after a moment its preview plays (only that one, and not while the wall is still moving) — and **a click** opens its
page (or plays it full screen — your choice). On a touch screen a tap picks a poster and a second tap opens it. For a
keyboard or a TV remote, the **arrow keys** move one poster at a time and pick the one in the middle, and **Enter**
opens it. **Esc** goes back to the library. Played full screen, a video uses the library's player (its volume,
controls and shortcuts); **Esc** or ✕ closes it and you're back on the wall. **−** and **+** make the posters smaller or larger. The bar hides itself while you browse.
4.5.0 (smoother): the posters load small copies of the thumbnails, just big enough for their size (the server makes
each once and keeps it in the cache folder's `.thumbs`); the posters just outside the screen are ready before they
come into view; and the picked poster doesn't follow the mouse while the wall moves.

**My Settings → Mosaic view:** poster size and shape (wide 16 : 9 — the default, as most videos are —, tall or
square), titles under the posters, the
preview and how soon it starts, what a click or Enter does, the order (the library's or shuffled), how many videos at most
(up to 5,000) and how fast the wall moves.

### Radar (4.0.0)

![The Radar](screenshots/radar.webp)

**Radar** in the sidebar lists new videos on PMVHaven with your favourite performers (♥ on a performer's page) and
whatever else you watch (4.3.0, below) —
videos that aren't in your library, so it looks different on purpose: its own colours (teal, violet, lime or ocean:
My Settings → Radar), and a "PMVHaven" label on everything. At the top are your favourites with how many new videos
each has; click one to see only theirs. Sort by newest, most viewed, most liked, best rated or longest.

![A Radar video playing from PMVHaven](screenshots/radar-player.webp)

**Hover** a video for its preview; **Add** (top corner of the card) puts it straight in the library, without opening
it. Once it's downloaded the card stays, greyed out, with the library's title and pictures — clicking it opens the
video in your library (or Server Settings → Radar can leave downloaded videos out).

Click a video for its details: it **plays straight from PMVHaven** in the library's player (4.1.0: the same controls
and starting volume; it waits for you to press play unless My Settings → Radar → Play when opened is on; no 720p,
download, search-this-frame, picture-in-picture or speed), in the qualities PMVHaven has — chosen under the player
(Automatic picks by your connection; **Original file** plays the file itself) — with its length, quality, views, likes,
rating, performers, tags, music and description. **Add to library** downloads it like any added video; **Open on
PMVHaven** opens its page; **Hide** takes it off your Radar (**Show hidden** brings hidden ones back).

**Finding your way around (4.2.0):** the search box looks in titles, uploaders, descriptions, tags, performers and
music. **Filters** narrows by uploader, tag, length, quality, upload day, new / in your library / not in it, minimum
rating and "a favourite named in the title"; with **Show hidden** on, also by why a video was hidden. More sorts:
oldest, found most recently, shortest, title and uploader. The two buttons next to the sort switch between **cards and
a table** (click a column heading to sort by it). **Right-click** a video — or its ⋯ button, or the menu key — for
**View**, **Add to library**, **Hide it, because…** (Duplicate, Not a PMV, Not interested, another reason in your own
words, or just hide it), **Show again**, **Open on PMVHaven** and **Copy link**. Hidden videos say why. The scope at
the top sweeps only while a look runs and says what it's looking for.

**Played from PMVHaven, or through your server (4.0.2):** PMVHaven's storage lets only pmvhaven.com's own pages
load its streams, so a browser on the app's address is often turned away (VLC isn't a web page — it plays them
fine). The player tries PMVHaven first; when that's refused it plays the same streams — every quality, seeking
included — **through your PMV Nexus server**, which fetches them from PMVHaven (through the proxy when downloads use
it), and remembers that for this browser; the bar under the video says which. Only that video's own files are
fetched this way. **Server Settings → Radar → Play videos** can make it always one or the other. If nothing works,
the player says so and offers the original file or the site.

**How it finds them:** once a day the Scheduler job **Radar: new videos with favourite performers** (07:19, change it
under Management → Scheduler) reads PMVHaven's newest uploads through its public API — with your PMVHaven key and
the proxy when they're set — 100 a page, until they're older than the window (7 days, plus 2 for videos released
after moderation). It picks out those whose performers are anyone's favourites, compared here like the library
compares names (case, accents, remembered fixes, merged names; with **Other names**, also the aliases of the
performer profile a favourite is linked to — one-word aliases shorter than 6 letters don't count), then reads their
details in batches and keeps the ones uploaded in the window that are long enough. The first look reads the whole
window; after that a look reads only what's new since the last one (a day back past it, to be safe) — the whole
window again when the favourites, the days or Other names change. At 30–150 uploads a day that's a few pages. The
page says what the last look read ("Read 1,240 uploads back to … · 3 with favourites"), and the log has a line per
look with what was found for whom. (4.0.0 searched PMVHaven per performer through its search, which ignores the
performer filter, so 4.0.0's Radar stayed empty.)

**Names in the title or description (4.1.0):** a video also counts when its title or description has a favourite's
**whole name** — "Angela White" finds "ANGELA WHITE & AFROJACK", but "Angel White", "Angela" or "White" alone never
match (case and accents don't matter; with Other names, aliases count the same way, one-word ones from 6 letters).
Such a performer shows dashed on the card ("in the title"), and the details list them under **Named in the title or
description**, as PMVHaven doesn't list them as performers of that video.

**Look for one performer (4.1.0):** pick a favourite at the top of the Radar and press **Look for … now** (or **Look
on the Radar** on their performer page) to ask PMVHaven for just their videos in the Radar's days, right away —
PMVHaven's performer filter (up to 3 of the spellings favourited), newest first, until the window's start. It adds to what the Radar shows, doesn't notify and doesn't change what the daily look has read.
Only for your own favourites. What it finds is kept by the app (the page never asks PMVHaven for the
list), with each video's thumbnail and hover preview saved in the generated files folder (`.radar`) — a few hundred
KB a video — so the page doesn't load them from PMVHaven every time. They're deleted when the video is downloaded
(the library has its own) or forgotten. Every user's favourites are looked up together, each person once however many
spellings were favourited. Each user gets one notification when new videos of their favourites are found —
"3 new videos with your favourite performers on the Radar", with how many for whom ("Aurora Vale 2 · Mira Stone 1") —
switched off for everyone under Server Settings → Radar → Notifications, or for yourself under My Settings →
Notifications → Radar. Admins can **Look now** on the page.

**What I watch (4.3.0):** **What I watch** at the top of the Radar sets what the Radar looks for, for you only:
- **My favourite performers** — on by default; switch it off to follow only the rules below.
- **Also watch** — rules: one part watches a **performer** (favourite or not), a **tag**, an **uploader** or a
  **creator**; **And…** adds parts, so a rule can be a combination (a performer *with* a tag, a creator *with* a tag…).
  A video shows when it matches every part of a rule. Names are matched like the library matches them; suggestions
  come from the Radar and your library.
- **Never show** — performers, tags, uploaders or creators you never want: a video with any of them stays off your
  Radar, even with a favourite in it.
**Named rules (4.4.0):** the editor lists your rules on the left (on a phone, above); each rule has its own section with
a **name** (left empty, it's named after its parts), a **colour**, an **On** switch (a switched-off rule keeps its parts
but finds nothing), its parts, **Duplicate** (to make a similar rule that shares some parts but not all), move up/down
and **Delete rule**. Rules sharing parts stay separate: a video found by two rules shows both. On the Radar each rule is
a chip of its own colour (◆, with its count, dim at 0) to show only what it found, and the same coloured chips mark
the videos it found on cards, in the table and on the video's sheet.
Up to 100 rules of up to 6 parts, and 200 exclusions. **Save and look now** (admins) starts a look right away; otherwise
the next look finds what you added (the whole window is read again when a list changes). Performers in your rules show
at the top with ◎ (favourites ♥) and can be looked for on their own; a video found only by a rule says which (**Found
for**, also a table column). The daily notification then says "{n} new videos on your Radar".

**Server Settings → Radar** (admins): on/off; how many days count as new (1–30); how long found videos are kept
(1–90 days); **pages per look** (1–500, 100 uploads each; a look stops there even if it hasn't reached the start of
the window — the page and the log say so; PMVHaven allows 100 requests a minute); **other names** (the aliases of
the performer profile a favourite is linked to); the shortest video; videos already in the library marked or hidden; the starting
quality (automatic, highest, lowest); how videos play (from PMVHaven, through this server when needed — or always
one of the two); notifications; keeping the thumbnails and previews (on by default). The Radar needs the permission **Radar** (Watching), which every
user has by default.

### Discover
**🎲 Discover** in the sidebar (the dice in the top bar on a phone) opens a random downloaded video; on a video's page,
**🎲 Random** (top right, above the player) opens another one. You won't get the same video twice until
you've been shown every video in the library; after that a new round starts, still skipping the 20% you saw
most recently. Each user has their own history.

### Help
**Help** (sidebar) has this guide, the changelog and **About**: the version, **Check now** for updates, a
prefilled bug-report link, server details and the license.

### Language
**My Settings → Language** sets the language of the interface for your account — on every device you sign in on.
**The server's default** follows what the admin chose; texts a language doesn't have yet show in English. Video
titles, names, tags and descriptions always stay as they are. The sign-in page has its own small language list
(🌐) at the bottom, for that browser.

Languages written right to left mirror the whole layout: the sidebar moves to the right, buttons and lists read
right to left. The player, its seekbar, the frames under it, charts and the duration slider stay left to right,
like time does.

**For admins** (the same tab):
- **Get languages from GitHub** lists the languages published with the app, with how much of each is translated.
  **Install** / **Update** downloads one; the server checks its size and SHA-256 against GitHub's list and every
  text in it before installing it. Nothing from a language file can run or change the page: texts are shown as
  plain text, and an entry whose `{placeholders}` don't match the English is ignored.
- **Install from a file…** installs a language file from this computer (no internet needed; also to try a
  translation before publishing it). The same checks apply; afterwards you see which texts were left in English
  and why.
- **Default language** is the one for the sign-in page and for accounts that keep “The server's default”.
- **Remove** uninstalls one. Installed languages are in `data/languages` and are part of every backup.

Making or updating a translation (with an AI model, too): [languages/TRANSLATING.md](../languages/TRANSLATING.md).

## Management

![Management → Scheduler](screenshots/scheduler.webp)

The **Server** section of the sidebar has **Tasks**, **Management** and **Settings** (the server's settings, called
Server Settings below). Management's tabs are the pages below; each one shows for people with its permission (see *Who may do what*), the admin sees all.
**Your own tab order** (3.4.0, Management and Server Settings): drag a tab to another place, or the **⠿** button at the
end of the tabs → move them up / down (works on phones too) → **Back to the usual order** to undo. It's saved with
your account, and the first tab is the one that opens when you come to the page.

| Page | What it does |
|---|---|
| Server Settings | Tabs: **Download** (folders — also performer photos and generated files, 3.12.0 —, downloads at once, retries, 4.0.0: **Details in the video files**), **Radar** (4.0.0, see *Radar* above), **Background work** (3.12.0: heavy steps at once, CPU share), **Proxy** (where to use a proxy, speed test), **Re-encode** (codec, quality, CPU use), **Uploads** (what to convert files browsers can't play to, and whether to do it without asking), **Performers** (alias merging, how often profiles refresh), **Duplicate scan** (when it runs and how videos are compared), **Logging** (on/off, where to record, level, how long to keep, how addresses show), **Credentials**, **Opening the app** (browser, open on start) |
| Users | Create, edit, disable and remove accounts; roles, groups and per-person permissions |
| Duplicates | Duplicate groups found by the scan, side by side; **Merged** and **Not duplicates** (3.12.0) |
| Names | Every tag, performer and music name: rename, merge misspellings, remove from every video, likely typos, remembered fixes, upper/lower case spellings |
| Songs | Songs heard in videos, waiting to be added to their Music; find songs in videos without music; settings |
| Faces | Performers recognised in videos by their face: matches waiting for you, approved ones, "Not them"; Scan; settings (3.12.0, see *Faces* below) |
| Maintenance | Sync from metadata files, sync with PMVHaven, repair everything, seekbar previews, video frames, **details in the video files** (4.0.0, see below), **thumbnails** and **file names** (4.3.0, see *Library*), untracked files |
| Scheduler | Run jobs on a schedule or immediately, with run history and live progress. 4.2.0: **every day** at one or more times, **on days of the week** (any days, several times each), **on days of the month** (29–31: the last day of shorter months), **every few hours** — counted from the last run, or only **between two times** and on chosen days — **one time** at a date and time (it switches itself off after it ran) or **cron**; every kind but one time can **skip dates**. Show the jobs as **cards**, a **table** or a monthly **calendar** (what ran, solid with ✓ ✕ !; what's due, dashed; coloured by job; click a day for its list). **System** jobs are built in — Daily backup, Weekly backup, Check for updates (daily), Daily duplicate scan, Match & refresh performers (daily) and Daily stats snapshot; they can be changed or disabled, not deleted. Backup jobs have their own options: parts, how many to keep, copy folders, upload to Filester |
| Backups | Back up and restore the database and settings; **Copies elsewhere** shows where backup jobs copy and upload theirs |
| Monitoring | (3.17.13) Live CPU / memory (this app and the whole computer) / network and what's being worked on; **Drives** — every drive with a folder of the app on it (the app, database, videos, cache, generated files, both photo folders, backups, logs), each with its % free and which folders are on it; **Memory** — the app itself, its worker process for heavy jobs, FFmpeg, the limit, whether the library is in memory |
| Stats | Two tabs. **The library:** the library's make-up; **Performers** (videos with and without, linked to which site, with photos), **Faces** (videos read, faces found, approved by you / by the app, Not them, waiting, how often a decided suggestion was right) and **Songs** (videos with and without music, listened to, songs heard / added / dismissed, by Shazam or Gemini). **Over time:** library growth, activity, failures and watching over 7 days … all, free space per drive in its own colour (% or GB), most watched |
| Logs | Everything the app does and every change made by a user |
| Tools | Status of FFmpeg, Python packages and other requirements |

![Management → Stats](screenshots/stats.webp)

**Users:** editing a user can rename, disable or set a new password (which signs them out everywhere).

**Who may do what (permissions, roles and groups).** Each feature is a permission — e.g. *Upload videos*, *Edit
details*, *Names*, *Remove videos*, *Stats*, *See Tasks*. Someone's permissions are everything they get from:
- their **role** — every account has one: **admin** (everything), **user** (browse, play, search, own settings),
  or a role you make (e.g. *moderator* with *Edit details*);
- the **groups** they're in — e.g. a group *Info helpers* with *Names*, so its members can fix tag and performer
  names;
- permissions given **to them directly** (Users → **Access** next to the person).

Nothing takes a permission away: they add up. Manage them under **Users → Roles** and **Groups** (create, edit,
delete; a role still in use can't be deleted) and **Access** per person (role, groups, own permissions, and what
they end up with). Changes apply on the person's next click — no need to sign in again; their menus update by
themselves. Only the admin manages users, roles, groups and permissions, and there is one admin. Pages and buttons
someone may not use aren't shown to them, and the server refuses them anyway.

**Network** (3.9.0): every request the app sends out (ThePornDB, FansDB/StashDB, PMVHaven, Gemini, VirusTotal,
Filester, update checks, photos from a link, extensions) is logged under the category *network*: failed ones, timeouts
and answers of 400 or more as warnings, slow ones (20 s or more) as info, the rest at Debug level. Requests to the app
are logged the same way — server errors and requests that got no answer as warnings, slow ones as info. Logged: method,
address and path, status, time and size; keys, tokens and passwords in addresses are left out, and headers and bodies
are never logged. The **User actions** view leaves the network entries out; pick the *network* category to see them.

**Logs** has search and filters (category, event, user, level, text). Click an entry for its full JSON
record (**Copy** copies it; **Copy error details** only the traceback, which also shows readably below);
**Export** downloads the matching entries as JSON Lines. Client addresses are hashed by default.

**Server Settings → Logging** switches logging off altogether (nothing is recorded anywhere) or chooses where it
goes — Management → Logs, the log file (`data/logs/backend.log`) and the console — the level (Debug, Info, Warning,
Error), when a new log file starts and how long old ones are kept, how long Management → Logs keeps entries, and how
client addresses are shown (pseudonym, last part only, full or not at all). Changes apply right away.

**The app stopped answering for a while?** (3.17.8) Every page is answered by one main loop in the server; when some
work holds it up for a second or more, the log has a warning saying where (search Management → Logs for “held up”):
“The app is held up (no answer for 1.0 s) by: …” and, once it's over, how long it lasted. Sending that line along with
a report points straight at the cause.

**How much memory does the app use?** (3.17.13) Management → **Monitoring** shows it: the app itself, the worker
process for heavy jobs, FFmpeg, and the limit. The log notes it 10 minutes after the start and every hour (search Logs
for "memory"). Most of it is the library and performer data, kept in memory while the app is used so pages are quick
(a few hundred MB for a few thousand videos); when nobody has used the app for 10 minutes and nothing is running, they
leave memory and are read again when needed. Since 4.0.0 they aren't read at start either — only when a page or a job
first needs them — so an app nobody uses stays small (about 80 MB with a few thousand videos, before the start-up
checks). Heavy jobs (faces, the duplicate scan, shared scenes, songs, fingerprints)
run in a separate worker process that closes a minute after its last job, giving back everything it used.
Server Settings → **Background work → Memory**: the memory limit (default 2 GB: from 80 % heavy work waits, above it the
worker process is stopped and its job is done again later), when the library leaves memory, and an optional restart
when idle above a size (4.0.0: 400 MB by default; 0 = never — a value you saved before is kept). The console,
Start-menu and service starts run the app under a small supervisor (run.py) that starts it again after such a restart;
the start after an idle restart skips the start-up checks (performer photos, faces, notifications), which their daily
jobs still do.

**Songs (finding the music in a video).** A video's ⋮ menu → **Find songs** listens to it: every 30 seconds a
12-second sample of its sound is recognised by **Shazam** (free, no key). Only these short sound samples leave the
server. What's heard is **suggested**, never added by itself:
- in the Find songs window — each song as soon as it's heard, while the scan goes on (3.4.0: add it right away if you
  like; "sample 5 of 12 · 2 song(s) so far" counts on through Gemini's clips too) — and in **Management → Songs** (all
  videos, newest first);
- each suggestion shows in how many samples it was heard and where (e.g. "3 of 8 samples at 0:35, 1:05, 1:35") —
  heard twice or more is the surest; a single hit is worth checking (**Open** goes to Shazam's page);
- **Add** puts it in the video's Music as "Song — Artist" (fix the name first if you like; it counts as your edit, so
  syncs keep it); **Dismiss** hides it for good for that video. Listening again doesn't bring back songs you added or
  dismissed, nor songs the video already lists. **Add all sure ones** adds every song heard twice or more (not ones
  only the AI named).
- **Stop** (3.17.1) in the Find songs window ends the scan after the sample it's listening to — e.g. when the first
  sample already found the song of the whole video. The songs heard so far stay; ones still waiting from an earlier
  scan stay too. Stop on **Tasks** does the same.
- **Find songs now** listens to videos that have no music (and weren't listened to in the last 30 days), up to 20 per
  run, newest first. To do it regularly: **Scheduler → new job → Find songs in videos without music**. For picked
  videos: **Select** in the library → **Find songs**.
- **Try again a bit later:** a sample Shazam doesn't know is tried once more 7 seconds further on (often past a sound
  effect or a transition); the result says how many were retried. Turn it off in the settings to use fewer requests.
- **Optional AI — Google Gemini:** the app can also ask Gemini, Google's AI. Save a free API key (from
  aistudio.google.com/apikey) in **Server Settings → Credentials → Google Gemini** (**Test key** checks it without
  using your quota). Then choose how songs are found — in the Songs settings for the Scheduler job and **Find songs
  now**, and each time you find songs by hand (a video's **Find songs**, or **Select → Find songs**):
  **Shazam** only; **Shazam, then Gemini** for the spots Shazam found nothing; **Shazam and Gemini** — a second
  opinion, useful when Shazam names the wrong song (both answers are listed); or **Gemini only**, for videos without
  well-known songs. Gemini gets a 20-second sound clip per spot (at most 3 per video by default) and names a song
  only when it says it's sure; its finds are marked **Gemini (AI)** and are never counted as
  "sure" on their own — check them. The free models are tried best first, falling back to the next when one is busy;
  when all are out of today's free quota, Gemini is skipped for an hour. Google may use free-tier requests to improve
  its products.
- Settings (Songs page, bottom): how often to sample, the most samples per video, videos per run, when to listen
  again, and Gemini's use. One video is listened to at a time; Tasks shows it, with **Stop**. Starting one while another
scan runs puts it on Tasks as "Waiting for the song scan that's running"; it starts by itself after.

Shazam is used through *shazamio*, an unofficial client of Shazam's app — free and without a key, but Shazam can
limit it (the scan then stops with "Shazam is limiting requests"; try later) or change it (an app update with a newer
shazamio fixes that). Mash-ups, sped-up or pitched songs and songs under loud sound effects are found less often.

**Names** has a tab for **Tags**, **Performers** and **Music**, and under it a tab for each part: the names
themselves, **Possible typos**, **Spellings**, **Remembered fixes** and **Removed** (3.17.16; the tab you're on is kept
in the address, so a link or a reload opens it again).
The names tab lists every tag, performer and music name with how many videos use it. **Rename / merge** changes a
name in every video that has it; typing an existing name merges into it (e.g. "aurora vael" → "aurora vale").
Typing the same name in other capitals rewrites every way it's written (e.g. "PMV" shown as "Pmv" → "PMV": all
videos get "PMV", and that's the spelling shown).
With **Remember** (on by default) the misspelling is also kept as a fix, so it shows corrected when it turns up again
on a new download or a sync (**Remembered fixes** lists them; **Forget** stops that without changing any video).
**Possible typos** suggests names only a letter or two apart (numbers that differ, like "Vol 2" / "Vol 3", aren't
suggested) — merge either way, or mark them as different. A performer's ThePornDB link moves with the name.
**Remove** (3.17.16) takes a name off every video that has it — a tag you don't want, say — and keeps it off every video
downloaded, synced or repaired later (the same as **Not a performer** on the Performers page). The **Removed** tab
lists what was removed; **Put back** lets the name come again and returns it to the videos it was taken off.

**Bulk edit:** in the library, **Select** (next to the layout buttons), click videos to pick them (or **Select this
page**; picks are kept across pages), then **Add to playlists…** (tick one or more playlists, or make a new one with
the picked videos) or **Edit tags, performers, music…**: what you add goes on every picked video,
what you remove comes off the ones that have it. These count as your edits, so syncs don't undo them.
The same bar also has (depending on your permissions) **Find songs**, **Repair / update**, **Re-encode…** (pick the
codec and its settings) and any extensions' actions: they queue every picked video and show which were skipped and why
(already in that codec, already queued, file missing…). **Redo Frames** (3.9.0) takes the video frames shown under the
player again for every picked video (the frames from the site, or 8 from the file), one after another on Tasks; a video
someone is watching still goes first. **Select all {n}** (3.9.0) picks every result of the current search and filters
(up to 5,000) — e.g. filter on vertical videos, **Select all**, **Redo Frames**. **Find faces** (3.17.0, with the
Performers permission while Faces is on) reads the picked videos' pictures again and compares them, as one Finding
faces on Tasks — now, or right after the one that's running; videos that aren't downloaded are skipped.

**Go to a page** (3.17.0): when some page numbers are hidden behind "…", the page bar (Library, Performers) ends with
a **Page** box — type the number and press Enter or **Go**.

**Names → Spellings** lists tags, performers and music written in more than one way (e.g. "Natural Tits"
and "Natural tits"). The app treats them as one and shows the spelling most videos use (on a tie, the newest one), so
it follows your library as new videos arrive; pick a spelling to always use that one, or **Automatic** to go back.
The videos themselves keep what PMVHaven wrote.

**Maintenance → Untracked files** finds files in your download and cache folders — and (3.12.0) the performer-photo
folders, playlist covers and the generated-files folder — that no video, performer or playlist uses, so you can
delete them. **Looked in … folders** (3.17.6) lists each one; a folder inside another one is looked at as part of
it. The database, backup, log and model folders aren't looked in: their files are the app's own, not videos' or
performers'. Your own photos and playlist covers can't be downloaded again: they're marked so, and deleting one asks
first. Performer photos in use are not listed (before 2.15.0 they were); a photo
no performer uses any more is listed as "performer photo". A re-encode's work file (`…_temp.mp4`) isn't listed
while it's being written; one left over from an interrupted re-encode is listed as "unfinished re-encode". Seekbar
previews of videos no longer in the library are listed as "seekbar preview", their video frames as "video frame".
(3.17.3) **Remove** without deleting files leaves every file of a video that was downloaded once — also one whose
file had gone missing and whose new download failed: its details JSON may be the only copy left of a video gone
from the site. Those files are listed here. Only a video that never finished its first download loses the details
fetched for it (a thumbnail you set yourself stays). **Remove** with **delete files** deletes everything of the video,
also your own thumbnail and the site's one kept beside it as "…_original". Remove never deletes a file another video in the library uses,
and each file it deletes is written to the log.

**Check technical details** (3.17.0): reads every video's codec, resolution, file size and duration from the file
again and corrects the ones the library has wrong — for example a video re-encoded before a restore from an older
backup, whose details still describe the original. It changes the details JSON too (so **Sync from files** doesn't
put the old values back), only reads the files, asks nothing of the site, shows on Tasks and can be stopped. It also
runs by itself **after every backup**, and **Repair / update** now always compares the details with the file (it
used to read them only when one was missing) — for the whole library or the videos you pick.

**Add to the library** (3.10.0): a video the app downloaded keeps its PMVHaven video id in its name
(`<creator> - <date> - <title> [<id>].mp4`; since 3.11.2 a long title is shortened with `...` so the id is always
complete — names from before that may have lost the end of the id, and are matched by its start when one library
video's id begins that way). If the library lost track of it — an older backup restored, a lost or
damaged database — it's listed with **can be added**. Pick it (or **Select the … that can be added**) and **Add to
the library**: nothing is downloaded and nothing is moved or renamed. Its details come from the site's API, as for a
new download; its leftovers of the same id — the thumbnail, preview clip and details (JSON) in the cache folder, a
`.funscript` next to the video — are linked again; then Repair / update fills in the rest (thumbnail, preview,
technical details, fingerprint) and seekbar previews and frames are made. A video the site doesn't have any more is
added too, from its file name and its old details JSON when that's there, marked as removed from the site, with a
thumbnail and preview made from the file. Its date added is the file's date. It runs as one job on Tasks (it can be
stopped), one site look-up a second. Not offered: a video the library already has (the file is a second copy —
"second copy of a library video"), and files without an id in their name (renamed by hand). Adding the link again
instead (Add videos) downloads the whole video again — into the same file name, replacing it, or next to it when the
site changed its title. The list is read again by itself once the job is done.

**Link back** (3.11.0): when the library has the video but its own file is missing, a file with its id is marked
**the library's file is missing — link back**: it's most likely that very video, renamed or moved. **Link back**
makes the library video use it. Such files are never deleted from this list (Delete selected skips them and says
why), and neither are files being added. Every file deleted here is written to the log by name. A thumbnail, preview, details JSON or funscript with a
library video's id is marked too (3.11.1): **the library video has none — link back** (it gets it back; never
deleted from here), or **older copy — the video uses another** (left behind, e.g. when the uploader's name or the
title changed; safe to delete).

**Check video files** (3.11.0) goes through every downloaded video and checks that its file is there, isn't empty
(0 bytes) and that ffprobe can read a video track from it. **Thorough** also reads the whole file through and
decodes a few seconds at three places (the check a re-encode makes first), which finds cut-off and damaged files but
takes about as long as reading the whole library. For a missing file it looks in the download folder for a file
no other video uses: the same name in another folder (moved), its video id in the name (renamed), or the `…_old`
copy a re-encode keeps. **Link this file** (or **Link the … found**) uses it; **Download again** gets the video
from the site again, keeping its details (not offered for uploads, nor for videos the site no longer has). Nothing
is deleted, moved or renamed by the check. The last result stays (in `data/file_check.json`), without the videos
fixed since; each problem is also written to the log. It can be scheduled too (Scheduler → Check video files).

### Faces

**Management → Faces** (3.12.0, people with the Performers permission) recognises performers in videos by their face,
**completely on this computer** — nothing is sent anywhere. The faces in each video's seekbar previews, thumbnail
and frames under the player are compared with the photos of the performers in your library (ThePornDB's, FansDB's /
StashDB's and your own). It's off until switched on in the settings at the bottom of the tab (Server Settings
permission).

**Animated videos** (3.17.4, **Server Settings → Performers → Animated videos**, **HMV** to begin with): videos with
one of these tags have nobody real in them, so Faces never reads them — not by itself, not from the Library's
selection, and their page's **Find faces** says why. Faces read in such a video before it got the tag are forgotten at
the next scan, with its waiting suggestions; ones you approved stay.

**Performers left out** (3.17.5): Faces looks only for the performers you want it to.
- **By gender** — the Faces settings' **Look for the faces of**: Female, Male, Trans, Gender not given (all four to
  begin with). The gender is ThePornDB's, or the one you set on a performer without a profile.
- **One by one** — a performer's page: **Leave out of Faces**, for someone whose face is hidden or changed in their
  photos on every site (it would only bring wrong suggestions). Untick it to look for them again. Kept by name, so it
  holds after the name is linked to a profile.

For a performer left out, their photos aren't read, no more of their photos are fetched from the sites (the ones in
the Performers folder stay — they're the performer's photos, not Faces'), and what Faces kept for them — the faces
read from their photos, the faces learnt from the sites and the suggestions waiting with them — is removed at once
(and again at each scan, for any left behind). Suggestions you approved or rejected stay. The videos read so far are
compared again without them.

- **Find faces now** reads the videos not read yet (and those whose pictures changed); **Read every video again**
  reads all of them. It's a job on Tasks (**Stop** works), and takes its turn like the other heavy work. With **Read
  new videos by themselves** on, a video is read after its seekbar previews or frames are made.
- **Waiting:** each match shows the face found in the video next to the performer's photo, the video, the **score**
  (how alike the faces are, 0–100: 36 is OpenCV's line for "the same person"; faces from the same photo shoot score
  in the 60s and up; small, blurred or turned faces lower), how many of the video's faces look like them, and
  **where**: "at 1:00" opens the video at that moment (3.13.0); the thumbnail has no time. Click the face to see the
  whole picture it was found in, with the face marked. **Approve**, or **Not them** — never suggested again for that
  video.
- **Approve adds the performer to the video's performers** (3.13.0) — the same as adding them with Edit details, so
  a sync or repair keeps them. On the video's page they're marked ☺ ("added by a face match"). **Undo** of an approval
  or **Not them** takes the performer off again — only when the approval added them, never one the video already
  listed. Approvals made before 3.13.0 are added to their videos once, at the first start of 3.13.0.
- **Finding your way in many matches** (3.13.0): search by performer or video name; **Sort** by score, performer,
  video, when found / decided, number of faces or time in the video, ascending or descending; a link from a performer's page shows
  only theirs. The list comes in **pages** with « ‹ Page n of N › ». Approve or **Not them** for the whole page,
  **Approve all from** a score, or **Remove all below** a score (removes the waiting ones below it for everyone; they
  come back only if the matching is changed and finds them again).
- **My Settings → Faces** (each person's own): matches per page (10–500, default 50), picture size (small / medium /
  large / very large), **Hide matches below this score** (only hides them for you), the sort, and on the video page:
  **Faces found** closed (default), open or hidden, and how many are shown at a time (default 6).
- **Approved / Not them:** every decision can be undone (**Undo** puts it back to waiting).
- On a video's page, people with the Performers permission see the waiting matches for it in **Faces found**, with
  Approve / Not them and a time to jump to. On a performer's page they see how many more videos may have their face,
  with a link to those on the Faces page.
- **Find faces** (3.14.1, in a video's menu, for people with the Performers permission while Faces is on): reads that
  video's pictures again and compares them now — or right after a Finding faces that's running. **Faces found** opens
  under the video and shows "Finding faces in this video…", then when it was read, how many faces it has and who may
  be in it (or that nobody is left to suggest).

**How matches are made** (3.13.0): each face found in a video counts for **one** performer only — the one it looks
most like, when that's at least the "suggest" score and a few points (the margin) closer than anyone else. A face
that looks most like a performer the video already lists counts for them and suggests nobody else. Only the best few
performers per video are suggested. (Before 3.13.0 every performer whose photo looked even a little like any face was
suggested, which made tens of thousands of weak matches; the first start of 3.13.0 compares again with the new rules
and removes the waiting ones that no longer qualify. Approved and Not them stay as they are.)

| Setting | Default | Meaning |
|---|---|---|
| Read the seekbar previews / thumbnail / frames | on | Which pictures of a video are read |
| Enlarge small pictures before reading | on | finds smaller faces in seekbar previews and frames; slower |
| Seekbar previews: every n-th picture | 3 | 1 reads all 100 |
| Faces smaller than | 32 px | are left out (too little detail) |
| Face found when the detector is at least | 0.85 sure | lower finds more faces, and more mistakes |
| At most … different faces kept per video | 40 | the clearest different ones |
| Faces in photos smaller than | 48 px | performer photos with only a small face are left out |
| Photos read per performer | 0 (all) | fewer is faster, more finds more |
| Also learn their face from the sites' other photos | on | 3.15.0, see below |
| Compare with at most … faces per performer | 50 | their photos first, then the sharpest site faces |
| A face from the sites is sharp enough from | 50 | sharp faces score about 150 and up; blurred ones under 50 |
| Suggest from a score of | 45 | waiting ones below it are removed |
| A face counts when it's … points closer to them than to anyone else | 5 | 0 = always the closest |
| At most … suggestions per video | 3 | the best ones |
| At least … faces in the video that look like them | 1 | |
| Approve by itself from a score of | 100 | 100 = never; adds the performer to the video |

**More faces from the sites** (3.15.0): a profile shows at most 10 photos, but the sites often have many more. Each of
those (ThePornDB's, FansDB's, StashDB's and Babepedia's) is read once — **Learning faces from the sites' photos** on
Tasks, after the photo check at start and with the daily job — and only a photo with **one sharp face** counts: its
face's numbers are kept in `data/derived.db`, the photo itself isn't. A face that doesn't look like the performer's
other faces (a wrong photo on a site) is left out. The Faces tab counts them (**faces learnt from the sites' photos**),
and a performer's page says how many of each Faces compares with. New ones make the next Finding faces compare every
video again (without reading them again).

Changing which pictures are read reads every video again at the next scan; changing the photo settings reads the
photos again; changing the matching only compares again. The faces found are kept in `data/derived.db` (they can be
made again); your decisions are in the library database and every backup. The two model files — OpenCV's YuNet face
detector (MIT license) and SFace recognizer (Apache-2.0) — come with Setup.exe and `install.sh`; a git checkout gets
them once with `python -m Tools.get_face_models` (it checks their SHA-256). If they're missing, the tab says so.

### Details in the video files (4.0.0)

PMV Nexus can write each video's details into the video file itself, so other players (VLC, MPC-HC, Kodi…), file
managers and media servers (Plex, Jellyfin, Emby) show them: **title**, **performers** (artist), **creators** (album
artist), **date**, **tags** (genre), **music** (composer), **description** and the video's **link** (comment). It works
for MP4, M4V, MOV, MKV and WebM files. Nothing is re-encoded: the file is copied once with the details written in,
the copy is checked (same video and sound, same length), then it takes the old file's place, keeping its date. It
needs free space for one copy of the file, and a video playing at that moment stops briefly.

- **Server Settings → Download → Details in the video files:** which details to write (an empty one removes that tag
  from the file), and whether **new downloads and uploads** get them right away (on by default).
- **Management → Maintenance → Details in the video files:** how many files need it, and **Write into N files** for
  the rest of the library — one job on Tasks, can be stopped, takes turns with the other heavy work. A file whose
  details you change later (Edit details, a sync, merged names) needs it again; the Scheduler job **Write details
  into the video files** does that on a schedule.
- A **re-encode** writes the details straight into the new file when the old one had them.
- Your **duplicate fingerprints** stay valid (the picture doesn't change).

## Credentials

**Server Settings → Credentials** holds everything the app needs to sign in to other services:

- **PMVHaven API:** your API key from pmvhaven.com/api-keys. **Test key** checks it with PMVHaven. The same key is
  used for porntubeai.com and hmvhaven.com.
- **External API:** the key the userscript sends. Use **Generate**, then **Show** to copy it. The userscript
  (`userscript/pmv-nexus.user.js`, install it in Tampermonkey or Violentmonkey) asks for the
  app's address and this key the first time. It keeps a list of what you've downloaded, refreshed once a day
  or from its menu (**Sync Downloaded List Now**), and marks videos on PMVHaven as Downloaded or Duplicate.
- **Google Gemini:** optional, free-tier API key for the AI step of finding songs (see *Songs*).
- **VirusTotal:** optional API key (free account at virustotal.com) for the uploads' fingerprint check.
- **FansDB / StashDB** (3.9.0): an API key for each (from your user page on fansdb.cc / stashdb.org; an account is
  needed), used only when you search a performer by hand. The GraphQL address is filled in
  (`https://fansdb.cc/graphql`, `https://stashdb.org/graphql`); change it only if they move. The key goes in a request
  header, never in an address or the log.

Passwords and keys are never shown again after saving; type a new value to replace one, or **Clear** to remove it.
Everything is stored encrypted in `data/secrets.db` with the key in `data/secret.key`, so keep the `data` folder
private.

Extensions can add their own credentials here.

## Extensions

Optional add-ons in an `extensions` folder in the app folder (you create it; the app never does). With none
installed, nothing below exists. **Server Settings → Extensions** lists what's installed — loaded, or failed with
the reason (details in the log) — and shows the settings panels they bring. Their actions appear in a video's menu
and in the library's picked-videos bar, their credentials under **Credentials**, and their permissions in the roles
editor. To install one: put its folder in `extensions`, run `python -m Tools.install_extensions` with the app's
Python (Setup does this itself) and restart the app; to remove one, stop the app and delete its folder.

## Proxy

**Server Settings → Proxy** sends some of the app's connections through a proxy (`socks5://host:port` or
`http://host:port`, with a username and password if it needs one):
- **PMVHaven, HMVHaven, PornTubeAI:**
  - **Not used**
  - **Split downloads:** downloads also run through the proxy, at the same time as the direct ones. With
    "Downloads at the same time" at 1 and one through the proxy, two videos download at once. More than 2 in total
    most likely gets downloads refused or slowed by the site.
  - **Everything:** details and downloads all go through the proxy.
- **Extensions' uploads:** uploads extensions make to other sites go through the proxy (only shown when an extension is installed).
- **Test the proxy** before relying on it. It compares the direct connection with the proxy: does it work, which
  address the sites see, latency, whether PMVHaven answers, and download speed. It also tells you if the proxy is
  slow enough to hold things up.
- **Check the proxy before using it** (on by default) tests it at most every 5 minutes. While it fails, nothing is
  sent through it: downloads carry on over the direct connection, and uploads fail with a message rather than going
  out without the proxy.
- HLS videos can only go through an HTTP proxy. SOCKS proxies need the `socksio` package (in requirements.txt).

## Sync with PMVHaven

**Management → Maintenance → Sync with PMVHaven** compares your downloaded PMVHaven videos with the site's
current data:

- **Preview** lists what would change, without saving anything.
- **Sync now** applies the site's tags, performers, music, rating and description, and stores the site stats
  (views, likes, dislikes, favorites).
- Videos the site no longer returns are listed as *not found on the site* and flagged as removed.
- Video files, file names and titles are never changed. Title changes on the site are only reported.
- Your own edits (Edit details) are kept.
- Videos flagged as removed show a 💀 badge in the library and a notice on their page.
- **Repair / update** (3.12.1) flags a video as removed too when the site clearly answers that it doesn't have it (HTTP
  404 / 410, or "not found"), asked twice. A site that can't be reached, a server error, "too many requests" or a
  refused (private) video never flags it — the repair fails with that reason instead. A removed video's repair makes
  what's missing from your file (thumbnail, preview) and ends as done. The flag is only a mark: no file is touched,
  and the next sync or repair that finds the video on the site again clears it.
- The result lists changes per field. Tags marked *reordered* kept the same entries in a new vote ranking.

To run it regularly, add a **Sync library with PMVHaven** job on the Scheduler page. Videos from
porntubeai.com and hmvhaven.com are checked against their own site, with the same API key; if a site's API
can't be reached its videos are skipped (never marked removed) and the report says so. The sync works without
an API key, but uses your key from **Credentials** when one is saved.

## Duplicate detection

Run it from **Management → Duplicates → Scan now**. It also runs on its own:
- every day, from the **Daily duplicate scan** system job on the Scheduler page (change its time or disable it there);
- about a minute after a download, a re-encode or a repair finishes — each switched on or off under
  **Server Settings → Duplicate scan → Scan automatically**. A batch (e.g. ten downloads) starts one scan after
  the last one, and only new or changed files are read. A download that finishes while a scan runs doesn't stop
  it: one more scan follows.

When a scan finds a pair it hadn't found before, the admins get a notification — "Possible duplicate: “New video”
— looks like “Older video” (94% match)" — that opens this page (more than 5 at once: one summary). Pairs marked
**Not duplicates** stay quiet. The pop-ups can be switched off in **My Settings → Notifications**.

Each group shows the copies side by side:
**Keep this one** removes the others (their files are deleted, the links stay known so they aren't
downloaded again), **Compare** plays them side by side, **Not duplicates** hides the group for good.

How a scan works:
1. Each video gets 10 small grayscale frames taken at fixed points (1/11, 2/11 … 10/11 of its length)
   plus an audio fingerprint. Only new or changed files are processed on later scans.
2. Videos are compared only with videos of a similar length (±5% by default).
3. Frames are compared position by position. Black, white or flat frames are ignored, so dark intros or
   fades cannot make unrelated videos look identical.
4. If the picture matches but both videos have audio that does not match, the pair is rejected:
   PMVs often reuse the same footage with different music.

| Verdict | Meaning |
|---|---|
| identical | The files are the same (same size and content) |
| duplicate | Same video, e.g. a re-encode or a different resolution |

Videos with too few usable frames (for example almost entirely black, or unreadable) are listed as
"unusable" in the scan status and are not compared.

The settings are on **Server Settings → Duplicate scan** (or under `duplicate_scan` in `config.yaml`):

| Setting | Default | Meaning |
|---|---|---|
| `algorithm` | `grayscale` | `grayscale`, `phash` or `combined` (either one matching) |
| `percent` | `96` | Required similarity |
| `samples` | `10` | Frames per video |
| `phash_quorum` | `0.6` | pHash: share of frames that must match |
| `duration_tolerance_percent` | `5` | Maximum length difference |
| `use_audio` | `true` | Reject matches whose audio differs |
| `audio_min_similarity` | `70` | Audio similarity needed (unrelated audio is ~50) |
| `workers` | `2` | Videos processed in parallel |

Changing any of them makes the next scan compare everything again.

**Merged and Not duplicates** (3.12.0, tabs at the top of Duplicates):
- **Merged** lists every copy removed as a duplicate, with the video it was merged into. One can be brought back:
  from its file when that's still in the download folder, otherwise downloaded again — only while the site still has
  it. **Server Settings → Duplicate scan → Switching a merged pair** decides how: **Get it back: keep both** (the
  pair isn't found as duplicates again), **Swap: keep it instead of the other one** (once it's back, the other is
  merged into it — playlists, favorites, watch positions and history move over) or **Ask each time**. (3.17.3) A
  swap only finishes when the copy that came back matches the other one (picture, sound and length) — otherwise both
  stay and you get a notification. It's forgotten when the copy's download fails, when either video is removed, or
  after 14 days, so a video you add again much later never takes the other's file away.
- **Not duplicates** lists the groups marked so; **Show again** lets the next scan find them again.
- A merge never deletes a file another video still uses, and the removed copy's watch positions and history move to
  the kept one.

## Backups

**Management → Backups → Create backup now** saves the library database and your settings into a zip file
(default folder `data/backups`). The installed languages, the performer photos you added and playlist covers are
always included (they can't be downloaded again). Each of these can be added, and the page shows how many files and
how much space each one is before you choose:
- **secrets**: the encrypted credentials (with their key) and extensions' saved sign-ins. Keep such backups private.
- **ThePornDB performer photos**, **thumbnails, previews and details files**, **video frames**, **seekbar previews**
  (all can be made or downloaded again; including them saves that time after a restore).
- **rebuildable data** (3.12.0): `data/derived.db` — shared-scene fingerprints and the faces found in videos (your
  face decisions are in the database, always included). Restoring a backup without it sets this computer's
  `derived.db` aside as `derived.db.pre-restore` (it belonged to the replaced database); it's made again by the next
  shared-scenes and faces scans.
- **the videos — the whole library**: needs as much free space as the library itself and takes long; the page asks a
  second time before including them.

Under the choices the page shows the backup's estimated size and the **free space where backups go**, updated every
few seconds; **Create backup now** is off while it wouldn't fit. Clicking it lists exactly what the backup will hold
and asks to confirm. The backup then runs in the background — **Tasks** shows the whole job and the step it's on,
each with its own bar — and a notification says how it went. It's checked again right before it starts (also for
scheduled backups: one that wouldn't fit fails at once and says why), and it stops by itself, removing the
unfinished file, if the disk fills up while it's being written. Pictures and videos are stored as they are (they're
compressed already), so a backup with the videos is about as big as the videos.

**Backup before installing an update** (3.13.0): Setup.exe, `install.sh` and `install.bat` make a backup before
they install an update (when a library is there), using the installed version's own code: the database, the
settings, the installed languages, your own performer photos and the playlist covers — the rest (thumbnails,
previews, frames, details files) can be made again by Repair / update, and the videos aren't touched by an update.
It's encrypted when a backup password is set, checked after it's written, and listed as "before installing an
update". If it can't be made, the installer says why and asks whether to go on anyway (No by default). The switch and
**Delete them after N days** (default 90) are on this page; only these backups are deleted by that, and only from the
backups folder (backups you made, scheduled ones and copies elsewhere are never touched). The app checks once at
start and with the daily update check. To undo a bad update: install the version you had, then **Restore** that
backup, then run Repair / update if pictures or details are missing.

**Where it goes:** **Save to** shows the folder this backup goes to — the backups folder unless you **Choose a
folder…** (e.g. a bigger or external drive; not inside the videos or thumbnails folders). The free space and the
check are that folder's. The page remembers your choice; **Back to the backups folder** undoes it. Backups saved to
other folders are listed too (with their folder), and can be downloaded, tested, restored and deleted like the
others; they're skipped while their drive isn't there. Backups you make here are never deleted by the app
(3.17.3; before, the backups folder kept only the newest `backup.keep`, 10) -- only scheduled jobs delete their own
older backups, and every deletion is written to the log. Scheduled backups go to the backups folder (and, 3.8.0, to
their job's copy folders).

**Split into parts:** **Split big backups into parts** (same panel) writes any backup bigger than the size you set
as numbered parts — `name.zip.001`, `name.zip.002`, … — of at most that size: 1.9 to 50 GB. It applies to scheduled
backups too. The list shows such a backup once, with its number of parts; **Download** offers each part, and Test,
Restore and Delete take all of them. Keep the parts together in one folder: 7-Zip opens the whole backup from the
`.001` part, and Setup restores it when you choose the `.001` file. (Joining them gives the plain zip:
`copy /b name.zip.0* name.zip` on Windows, `cat name.zip.0* > name.zip` elsewhere.) A drive formatted FAT32 can't
hold files over 4 GB — use exFAT or NTFS for bigger parts.

**Scheduled backups and copies elsewhere (3.8.0).** Two backup jobs are built in on the Scheduler page: **Daily
backup** (the database and settings, keeps 7) and **Weekly backup** (also thumbnails, previews and details files,
video frames and seekbar previews, keeps 4 — an install from before 3.8.0 keeps what its weekly backup did until
you change it). Add more with **Add job → Backup**. Each backup job has its own options (**Edit**):
- **What goes in** — the same parts as on this page.
- **Keep** — how many of *this job's* backups stay, in the backups folder, in each copy folder and on Filester.
  Older ones of the job are deleted (each one named in the log); backups made here by hand (and before 3.8.0) are
  never deleted by the app (3.17.3).
- **Also copy each backup to** — up to 5 other folders: an external drive, a second disk, a network share. Every
  copy is read back and checked byte for byte against the backup before it gets its name. A folder that can't be
  reached (a drive that isn't plugged in) is reported; the other copies are still made. Copy folders are listed
  under **Copies elsewhere** below and their backups in the list, ready to test or restore. In a copy folder only
  the job's own backups are ever deleted — nothing else in it.
- **Upload to Filester** — also to a private folder (“PMV Nexus backups”) on [Filester](https://filester.me), with
  the API key from **Server Settings → Credentials → Filester**. Only what may leave the computer goes: the backup must be
  encrypted (a **Backup password** must be set), the credentials (**Secrets**) and the videos can't be ticked, and
  the backup is made in parts of at most 9 GB (Filester takes files up to 10 GB; set **Part size** 1.9–9).
  Filester's storage per account isn't limited; its API docs say files nobody downloads for 45 days are deleted.
  The job removes its own uploads beyond its **Keep** after a new one is up. Only uploads this app made (recorded in
  `data/cloud_backups.json`) are ever deleted there. To restore one, download its file(s) from Filester and choose
  the `.zip` (or `.zip.001`) in Setup, or put them in the backups folder.
- **Part size** — 0 uses **Split big backups into parts** below; or 1.9–50 GB (1.9–9 with the upload).

**Create backup now** can upload too: tick **Also upload to Filester** (it needs the key and a backup password; the
credentials and the videos can't be ticked then). The backup is written in parts of at most 9 GB (the split size
above when that's smaller), and the Filester copies of hand-made backups keep `backup.keep` (10).

A copy or upload is only made after the backup passed its restore test. When one fails, the job's run shows
*failed* with what went wrong, and a notification says so — the backup itself and the other copies are kept.

**Names and the report inside (3.8.0):** a backup is named
`pmvnexus_backup_<date>_<time>_v<version>_<flags>.zip` — e.g. `pmvnexus_backup_20261125_183250_v3.8.0_a0b1c1d1e1f0.zip`
— so file managers sort backups by date and the name says which version made it. The flags are a letter per part,
then 1 (in it) or 0 (not): **a** credentials, **b** ThePornDB photos, **c** thumbnails, previews and details files,
**d** video frames, **e** seekbar previews, **f** the videos. The database and settings are always in. Inside every
backup, `backup_report.md` describes it for a person: what started it (the Backups page and who, or which Scheduler
job), when, the app version, a checklist of the parts with their file counts and sizes, the split size, password
protection, where it was saved and where it's copied or uploaded, and the steps with their times. The app never reads
it back — it's for you when looking into a backup. Older names (without version and flags) keep working.

**Backup password:** with a password set under **Backup password** on the same page, every new backup (manual or
scheduled) is an encrypted zip (AES-256) — marked 🔒 in the list. Nobody can open it without the password, the app
included; 7-Zip or WinRAR open it with it. The password can't be recovered, so keep it in a password manager.
Restore and **Test** use the saved password, and ask for it when it doesn't open a backup (e.g. one made with an
earlier password). Changing or removing the password doesn't change backups already made. Recommended when backups
include secrets or are copied off the computer. Without the password only the date can be read from inside such a
backup (3.8.0); the Backups page reads the rest with the saved password, and describes a backup it can't open from its
name. Note that a password-protected zip hides the files' contents, not their names: anyone can list the names of
the files inside (thumbnail names contain video titles).

**Restore test:** right after each backup is made, and with **Test** next to any backup, the app opens it like a
restore would — without changing anything — and checks that every file in the zip is intact, everything listed is
there and restores inside the app's folders, the database passes SQLite's integrity check (with its number of
videos, users and playlists), the settings can be read, and this version of the app can restore it. The videos of a
backup that has them are checked by their sizes, not read back (that would take as long again). The result shows next to the backup; a failure is also
a notification. A **Restore test of the newest backup** job can be added on the Scheduler page.

### Restoring

**What a backup holds:** the library database (videos, their details and your edits, users, roles and groups,
playlists, watch history, stats, notifications), `config.yaml`, the settings changed in the app
(`data/settings_overrides.json`) and the performer photos you added. Optionally the **secrets** (credentials, their key, site sign-ins)
the pictures (thumbnails, previews, frames, seekbar previews, ThePornDB photos), and the **video files** when
"The videos" was ticked. Without them, keep a copy of the download folder yourself (another drive, a NAS). Restoring
a backup with the videos puts them back into the videos folder — the one you pick for this computer when it
differs — and skips the ones already there. Restoring a password-protected backup that the saved password opens
doesn't make a decrypted copy first any more (3.7.0), so it needs no extra space.

**How a restore works:** click **Restore** next to a backup, then restart the app (`start.bat` or `run.py`). Until
the restart nothing changes, and **Cancel the restore** on the Backups page calls it off. At the start the backup is
put back before the database opens; every file it replaces is kept next to the original with a `.pre-restore`
suffix, so a restore can itself be undone by renaming those back. Files from inside the app folder go back there
(wherever the app now lives); files that were outside it — e.g. a cache folder on another drive — go back to the
same full path. Press **Test** first if you're unsure about a backup: it checks everything without changing
anything.

After a restore you sign in with the accounts and passwords **from the backup**.

**Backups from other versions:** a backup made by an older version (back to 1.2.0) restores as is — at the start
after the restore the app adds what's new to the database and reads settings saved under old names. A backup made
by a **newer** version is refused ("Update the app first") — update the app, then restore.

#### Scenario 1 — undo a mistake on the same computer
A bad bulk edit, a wrong merge in Names, deleted playlists…
1. **Create backup now** first (so today's state can be got back too).
2. **Restore** the newest backup made before the mistake, restart.
3. Anything done after that backup (new downloads, edits) is gone from the library — the video files of new
   downloads stay in the folder: **Maintenance → Untracked files** lists them, and **Add to the library** there
   brings them back without downloading them again (3.10.0).

#### Scenario 2 — the database is damaged
Errors like "database disk image is malformed", or the app won't start after a crash or power cut.
1. Start the app if it starts at all (or skip to step 3).
2. **Management → Backups → Test** on the newest backup, then **Restore** it and restart.
3. If the app won't start: a restore can't be picked in the app, so copy the backup zip somewhere safe, rename the
   broken `data/library.db` to `library.db.broken`, start the app (it makes an empty library; create an admin account with
   the setup code, see *Start the app*), then restore from **Backups** as above — your old accounts come back with it.

#### Scenario 3 — a new computer, or reinstalling
1. On the old computer: **Create backup now** with **secrets** ticked (otherwise you'll type the credentials in
   again). Copy the zip from `data/backups` and the whole **download folder** to the new computer (or its drive).
2. Install the app on the new computer from the backup:
   - **Windows:** double-click `install.bat` and drag the backup zip into its window when it asks.
   - **Any OS:** install (see *Install*), then start once with `python run.py --restore path/to/the-backup.zip`.

   A backup with a password asks for it. Then the console shows the **folders from the backup's settings** and
   whether each exists here. One that can't be reached (another drive letter, a Windows path on Linux) must get a
   new place; type a number to change any other — e.g. the folder you copied the videos to. Enter keeps the list.
   The restored files go to the new places, `config.yaml` gets them, and at the start the app finds the videos,
   thumbnails and previews there. The app starts with everything from the backup — sign in with your old account
   (no setup code needed), on the port in the backup's `config.yaml`.

   Or: start the new install once, create a temporary admin with the setup code, put the zip into `data/backups`,
   then **Test** and **Restore** it on **Management → Backups** and restart.
4. **Folders:** done in step 2 for the `install.bat` / `--restore` way. With the other way, the restart shows the
   same folder list in the console. Changing them later in the app also works: open **Server Settings → Download**, set the download folder (and the cache folder) to the new place
   with **Move the videos already downloaded** turned **off**: the app finds the videos there by the same names
   and links them back (the message says how many). Same for the cache folder (**Move the files already cached**
   off), or let the thumbnails and previews be made
   again (Maintenance → Repair everything).
5. Check **Tools** (FFmpeg and the Python packages on the new computer) and, if you didn't include secrets,
   **Server Settings → Credentials**. Extensions' sign-ins may have to be done again, and extensions themselves
   aren't in backups — copy the `extensions` folder yourself.

Moving between Windows and Linux works the same way; only the folder paths in step 4 change.

#### Scenario 4 — only the settings or credentials
A backup always restores everything it has, so there's no partial restore. To move only credentials, use a backup
with secrets on a fresh install, or type them in again. To go back to the default settings, delete
`data/settings_overrides.json` while the app is stopped.

#### Good habits
- Keep the weekly backup job on, and add **Restore test of the newest backup** to the Scheduler.
- Copy backups off the computer now and then — a backup on the same disk doesn't survive that disk failing.
- Backups with secrets hold the key to your credentials: set a backup password, or keep them private.

## Security

Made for a home network or VPN. What the app does to stay safe there:
- **Sign-in:** after 5 wrong passwords for an account (or 20 from one address) within 15 minutes, signing in waits a
  minute, doubling each time up to 30 minutes. A wrong username takes as long as a wrong password, so names can't be
  guessed from the timing.
- **Requests from other sites** (including other web apps on the same computer) can't change anything here.
- **Headers:** a strict Content-Security-Policy (only this app's own scripts), no framing, no file-type guessing,
  no referrer to other sites; the server doesn't say what software it runs; API answers aren't cached.
- **Regular users** see file names, not the server's folders, and not who added a video; the exact Python / OS /
  FFmpeg versions, Tasks and the duplicate scan are for admins. `/api/health` (no sign-in) says only what's ok.
- **Uploads:** see *Uploading your own videos* (type check, contents check, virus scan, re-writing, one at a time).
- **API documentation** (`/docs`, `/redoc`, `/openapi.json`) is for the admin only; anyone else gets a "no
  permission" page that takes them back to the library after 5 seconds.
- **Favorites** are private to their owner. Request bodies (which can hold passwords) are never logged.

## Android app (4.3.0, the full app 4.4.0, updates 4.5.0)

**PMV Nexus for Android** runs on phones, tablets and Android TV (Android 8 or newer). Download
`PMV-Nexus-Android-<version>.apk` from the release (the same page as Setup.exe) and open it on the device; Android asks
to allow installing from your browser or file manager the first time. On a TV, use a file manager app or
`adb install`.

- **From your server (4.6.0):** the server keeps the app of its own version — Setup.exe brings it, and on Linux /
  macOS install.sh (and the server's daily update check) gets it from GitHub. In the browser on the phone, open
  **Help → About → Android app → Download the app**: no GitHub or internet needed, only the server. Admins can also
  **Get it from GitHub now** there.
- **Sign in** with your server's address — as you open PMV Nexus in the browser, e.g. `192.168.1.20:8676` (`http://`
  is added when you leave it out; `https://` works too, also with your own certificate installed on the device) — and
  your account. It stays signed in as long as a sign-in in the browser lasts. What you see follows your account's
  permissions, as in the browser.
- **Everything native (4.4.0):** the app has its own screens for almost every page of the web app — the **Library**
  (search, sort, every filter, saved searches, picking videos for bulk actions: playlist, edit tags/performers/music,
  repair, re-encode, songs, remove; **Save as a smart playlist**), the **video page** (player, details, performers,
  tags, music, PMVStash scene, technical details, faces, related videos, rename, thumbnail, re-encode, media info),
  **Performers** and each performer (photos, facts, links, similar, videos, add a photo), **Playlists** (play,
  shuffle, reorder, smart playlists, download all), the **Radar** with **What I watch** (named rules), **Discover** (a random video),
  **Connections** and the **Mosaic**, **Now playing**, **Add videos** and **Upload** (a file from the phone),
  **Tasks**, **Notifications**, **Help**, and for admins **Server Settings**, the **setup wizard** and
  **Management** (users, roles and groups, duplicates, names, songs, faces, maintenance, scheduler, backups,
  monitoring, stats, logs, tools). Pages change live as the server works (the same live updates as the browser).
  Sharing a PMVHaven link to the app adds it.
- **Player:** the device's own player (hardware decoding) — inline on the video page, full screen, as a **mini
  player** while you browse, and **picture-in-picture** when you leave the app. Swipes on a touch screen: brightness on
  one half, volume on the other (which side is yours to choose), double-tap a side to skip; on a TV the remote works
  the controls. It plays the next related or playlist video by itself when you want. Where you stop is saved on the
  device and on the server, so the browser continues there too (and the other way round), and the browser's
  **Now playing** shows what the app plays.
- **Make it yours (My Settings, 4.4.0):** **Look** — theme (dark, AMOLED black, light, as the system), accent colour,
  text size, rounded corners, card size and what cards show, grid or list; **Layout** — bottom bar on/off and its
  items, the menu's order and what it hides, the start page, the library's sort and page size, asking before removing;
  **Player** — gestures and their side, double-tap skip and its step, speed, orientation, quality (original or
  re-encoded stream), picture-in-picture, start muted, loop, autoplay and how long the controls stay. These belong to
  **this device** only. A few general ones are **shared with your account** and so with the browser: default sort,
  related videos, resume playback, the watched bar, chip colours, Radar sort, saved searches, notifications (toasts)
  and the language.
- **4.5.0:** the library shows only downloaded videos (as the browser: no half-empty cards of videos still being added
  or merged into another); its search box has the browser's hint and **?** for the search tips (tap one to search for
  it), and it no longer covers the menu button; the sort window has two equal buttons for the direction (worded for the
  sort: newest / oldest, A → Z, longest…), which change the current sort at once; the bottom bar's names shrink to
  fit instead of being cut off. **Connections:** tap a performer (or tag) to put them in the middle with their videos
  as thumbnails, as in the browser — **Who they're with** adds the others in those videos, tapping someone moves them
  to the middle, a video shows its details with **Open**, and the graph button (or Back) returns to everyone.
- **4.6.0:**
  - **Player:** a lower bar, the gear has the speed (the empty "Audio" entry is gone), and a **loop** button
    (a playlist: shuffle, and loop all too).
  - **Mini-player:** swipe the video page's player **down** and the video carries on in the mini-player (half as high
    again as before); swipe **up** for full screen.
  - **Screen:** stays on while a video plays (also in the mini-player); after a long time without a touch (1½ hours by
    default) **Are you still there?** asks, and pauses the video when nobody answers within a minute.
  - **Turned face down**, the phone pauses the video (as it silences a call).
  - **Playlists:** playing a playlist shows its queue on the video page (jump to a video, take one out, move it up,
    stop the playlist); the device's playlist shows **n / total** in full screen, for the same.
  - **Mosaic:** a tap plays the poster's preview, again and again until it leaves the screen, and a second tap opens
    it (or a tap opens it, as before), with or without sound.
  - **Connections:** a performer's video thumbnails grow with the zoom, and a picked video's thumbnail fades into
    its preview and back.
  - **Library:** cards are all the same height; the creator and the performers show in their colours.
  - All of these are in **My Settings → Player**, grouped (Autoplay first).
- **Offline:** the download button on a video (or **Download all** on a playlist) saves it on the device (in the app's
  own folder, which other apps can't open), with Android's download notifications; it carries on when the app is
  closed. Downloaded videos play without a connection — also when signed out — and **Delete** (or Downloads → ⋮ →
  **Delete all downloads**) removes the copy; the video stays on the server.
- **Signing out** keeps the downloads (they still play signed out) unless you tick **Also delete the downloads**
  (4.6.0). **Removing the app** deletes everything it kept: downloads, settings, the sign-in and any downloaded
  update (Android removes an app's own folders; backups of the app are off). A downloaded update is deleted once
  it's installed.
- **Downloads (4.6.0, was "On this device"):** shows how much room the downloads take, and what's free on the device.
- **The device's playlist (4.5.0):** **Downloads** is also a playlist of everything saved there: **▶** plays them
  all, one after the other (the player's next / previous buttons work), **🔀** in a random order, and tapping a video
  plays from there. ⋮ → **Arrange the order** (up / down), **Newest first** or **By title** sets the order, and
  **Repeat the list** starts again at the end. The order is kept on the device.
- **App updates (4.5.0; from your server 4.6.0):** menu → **App updates** shows the version on the device, your
  server's, the app your server keeps and the newest release. **Get updates from**: your server, else GitHub (the
  default), only your server (phones without internet: the server also tells what GitHub's newest release is, from
  its own update check), or only GitHub. It looks for a newer app — each time the app opens, daily (the default),
  weekly or only when you tap ↻. **Which version**: the newest release, or the one matching your server's version.
  **Download** fetches the APK (checked against the release's SHA-256), **Install** hands it to Android, which asks you
  to confirm; the first time, Android asks you to allow installing from PMV Nexus. **Download by itself** fetches an
  update in the background when one is found; **Skip it** stops the reminder for that version. An update installs only
  over an app signed with the same key: a test-signature build needs the app removed first (the page says so).
- **App lock** (My Settings → Lock): a **PIN** (4–12 digits, kept only as a salted hash), optionally **fingerprint or
  face**, and when to lock again (at once, or after 1, 5 or 15 minutes in the background). Five wrong PINs: wait 30
  seconds. **Hide from recent apps and screenshots** (on by default) blanks the app in the recent-apps list.
- **Updates:** a new version installs over the old one when both are from this project's releases. A build marked
  "test signature" in the release notes needs the old app removed first (its downloads go with it).

## Updates

The version is shown under the app name in the sidebar. **Help → About → Check now** looks for a newer
version on GitHub; the daily "Check for updates" system job also runs automatically. Only **published releases**
count (3.11.5): a new tag `vX.Y.Z` with its release, not commits on the main branch, test builds of the Release
workflow, drafts or pre-releases. When one is newer than yours, admins get a highlighted **New version**
notification at the top of the bell, with **See what's new and download** (the newest release's page, when there
are several). It's shown once per release, replaced by the next one, and goes away once you've updated.

To update, download the new version (or `git pull`), then run `pip install -r requirements.txt` and
restart the app. Browser tabs that were open during the update show a **Reload** notice.

**What an update changes** (3.12.0): when a new version changes how the library is stored, it does so in numbered
steps at the first start, after copying the database to `data/backups/before-upgrade` (the last 3 copies are kept).
A long step shows an **Upgrading** screen until it's done; a step that fails is tried again at the next start and
the app keeps working with what it has. Before installing, Setup.exe and the install scripts also make a
**backup** of the library (3.13.0, see Backups). Setup.exe, `install.sh` and (3.12.1) `install.bat` say beforehand which
changes an update makes and about how long they take, and you can cancel — after a `git pull`, run the install script
again before starting the app to see it (or `python -m Tools.upgrade_plan`, which only reads). If the library was
already used by a **newer** version, an older one refuses to open it (Setup and the install scripts stop too), so it can't damage it; to force it anyway, start the app with
the environment variable `PMV_ALLOW_OLDER_APP=1`. The steps done so far are listed in **Help → About** (admins).

**Going back to an earlier version** (4.0.0): when an update doesn't suit you, go back to the version you had.
**Windows:** Start menu → PMV Nexus → **Roll back PMV Nexus**; **Linux / macOS:** `./install.sh --rollback` in the
app's folder (or `python -m Tools.rollback` with the app's Python). It lists the versions you updated from (the
backups Setup and the install scripts make before an update), asks which one, closes the app (also the Windows
service), puts back that backup — the library as that version left it, every replaced file kept as
`<name>.pre-restore` — and installs that version again: on Windows its Setup from the GitHub release, checked against
its SHA-256 (then follow Setup as usual), on Linux by checking out its tag and running `install.sh`. It works even when
the app itself doesn't start. **Management → Backups → Go back to an earlier version** shows the choices and how to
start it.
- What changed after the update (videos added, ratings, playlists) isn't in that backup; new video files stay on disk
  and Maintenance → Untracked files adds them back.
- The newest 3 backups made before updates are always kept for this, whatever *Delete them after* says.
- `--list` only lists, `--to 3.17.16 --yes` goes back without asking, `--no-install` only puts the backup back (install
  that version yourself).

## Troubleshooting

- **The app does not start:** run it from a terminal (`python run.py`) to see the error, and check the
  **Management → Tools** page.
- **"Couldn't read the video's length" (seekbar previews, video frames) before 3.4.0:** fixed in 3.4.0 for names
  with characters like "＊（）". Make the ones that failed again with **Management → Maintenance → Seekbar previews /
  Video frames → Make the … missing**.
- **Forgot the admin password:** stop the app and run
  `python -m backend.create_admin --reset-password --username <name> --password <new>`.
- **Downloads fail with "The site didn't give the file (HTTP 403)":** the site doesn't offer that video for download
  (or it's private or removed). Check the video on the site; with your API key saved, private videos you can see
  may work.
- **"The site's API didn't return this video":** the link's video isn't known to the API (removed, private, a
  link from another site) or the site is down.
- **Logs:** `data/logs`.
- **Still stuck?** Use the bug-report link under **Help → About**.
