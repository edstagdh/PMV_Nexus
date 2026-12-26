# Changelog

All notable changes to PMV Nexus are listed here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/). The current version is in the `VERSION` file.

## [4.6.0] - 2026-12-26
<!-- summary: The server keeps the Android app (Setup.exe ships it), so phones install and update it from the server; and many Android player and library improvements. -->

### Added
- **The Android app from your server:** the server keeps the APK of its version (`runtime/android`): Setup.exe ships
  it, install.sh and the daily update check get it from the version's GitHub release (checked against its SHA-256),
  `python -m Tools.get_android_app` by hand. **Help → About → Android app** downloads it (and admins can get it from
  GitHub now). The app updates from your server first (My Settings → App updates → Get updates from: your server, else
  GitHub / only your server / only GitHub), so phones without internet can update; the server passes on what its own
  update check knows of GitHub.
- **Android → playlists while playing:** the video page shows the playlist's queue (jump, take out, move up, stop
  the playlist); full screen shows the device playlist's place with the same choices.
- **Android → pause when turned face down** (while playing; My Settings → Player).
- **Android → the screen stays on while a video plays** (also in the mini-player), and **"Are you still there?"**
  after a long time without a touch (1½ hours by default; 30 minutes to 3 hours or never), pausing when nobody
  answers within a minute.
- **Android → swipe the player down** on a video's page: the video carries on in the mini-player; up: full screen.
- **Android → Mosaic:** a tap plays the poster's preview (looping until it leaves the screen), a second tap opens it;
  sound optional.
- **Android → Connections:** a picked video's thumbnail fades into its preview and back.
- **Android → Downloads:** the room they take and what's free on the device.
- **Android → signing out** can also delete the downloads.

### Changed
- **Android → "On this device" is now "Downloads".**
- **Android → player:** a lower bar under the video, a loop button (and shuffle / loop all for a playlist), the
  gear's empty "Audio" entry gone; the mini-player is half as high again.
- **Android → library:** all cards the same height; the creator and the performers in their colours (cards and list).
- **Android → My Settings → Player** in groups, Autoplay first.
- **Android → Connections:** thumbnails grow with the zoom (and are sharper).
- A downloaded app update is deleted once it's installed.
- `.gitignore`: your IDE's project files; `android/.gitignore`: Kotlin's `.kotlin/` folder.

### Security
- Dependabot's alert for Pillow (GHSA-rr9w-vmjp-9cg9, ImageMath integer divide / modulo): PMV Nexus never uses
  `ImageMath`, so it can't be reached here; no Pillow release with the fix was available yet (Pillow stays 13.0.0).

## [4.5.0] - 2026-12-26
<!-- summary: The Android app updates itself from the GitHub releases and plays what's saved on the device as its own playlist; Currently Playing gets a badge and counts Radar videos; a smoother Mosaic. -->

### Added
- **Android → App updates:** a page of its own (menu) with the version on the device, the server's and the newest
  release; looks for a newer app on the project's GitHub releases (each time the app opens, daily, weekly or only when
  asked), for the newest release or the one matching the server's version; downloads the APK with a progress bar,
  checks it against the release's SHA-256 and its signature against the installed app's, and installs it through
  Android's installer (it asks you to confirm). Release notes, older releases, **Skip it** and **Download by itself**.
  The menu and the bottom bar's **More** show when an update is waiting.
- **Android → On this device as a playlist:** play everything saved on the device one after the other (or shuffled),
  with the player's next / previous buttons, in an order you arrange (or newest first / by title), optionally repeating.
- **Currently Playing badge:** the sidebar (and the Android app's menu) shows how many videos are being played.
- **Radar videos on Currently Playing:** a Radar video played in the browser or the app counts and shows (marked
  Radar, opening on PMVHaven) for people who may see the Radar.
- **Android → Connections:** tapping a performer (or tag) puts them in the middle with their videos as thumbnails, as
  in the browser; "Who they're with" adds the others in those videos; tap a video for it, someone else to move them to
  the middle.
- **Android → library search tips:** the browser's hint in the search box and **?** with the examples.

### Changed
- **Smoother Mosaic** (browser and app): small copies of the thumbnails just big enough for the posters
  (`/api/library/{id}/thumbnail?w=…`, made once and kept in the cache's `.thumbs`, which Untracked files leaves alone),
  the posters just outside the screen are ready before they show, tiles already on screen aren't drawn again, and the
  picked poster doesn't follow the mouse while the wall glides. Thumbnails with a version in their address are kept by
  the browser for 30 days.
- **Android → Sort window:** two equal direction buttons worded for the sort (newest / oldest, A → Z, longest…) that
  change the current sort at once.
- **Android → bottom bar:** names shrink to fit instead of being cut off ("Connections").

### Fixed
- **Android → library:** videos merged into another (and ones still being added) showed as half-empty cards: it shows
  only downloaded videos now, as the browser.
- **Android → library:** the search box covered the menu button.
- **Currently Playing** never counted Radar videos (the Radar's player didn't report).

## [4.4.0] - 2026-12-26
<!-- summary: The Android app becomes the whole app — native screens for almost every page, a mini player and picture-in-picture, its own look, layout and player settings — and Radar rules get names, colours and their own editor. -->

### Added
- **The full Android app.** Native screens for almost every page of the web app: the **Library** (search, sort, every
  filter, saved searches, picking videos for bulk actions, **Save as a smart playlist**), the **video page** (inline
  player, details, performers, tags, music, PMVStash scene with link/unlink and fingerprints, technical details, faces,
  related videos, rename, thumbnail, re-encode, songs, media info, remove), **Performers** and each performer (photos,
  facts, aliases, links, similar performers, videos, adding a photo from the phone or a link), **Playlists** (play,
  shuffle, edit, reorder, smart playlists, download all), the **Radar** and **What I watch**, **Discover**,
  **Connections**, the **Mosaic**, **Now playing**, **Add videos**, **Upload** (a file from the phone), **Tasks**,
  **Notifications** and **Help**; for admins **Server Settings**, the **setup wizard** and **Management** (users,
  roles and groups, duplicates, names, songs, faces, maintenance, scheduler, backups, monitoring, stats, logs, tools).
  Pages follow your permissions and update live with the server's events. Sharing a link to the app adds it.
- **Android player:** inline on the video page, full screen, a **mini player** while you browse and
  **picture-in-picture**; double-tap to skip, brightness/volume swipes on the side you choose, plays the next video by
  itself, original file or the re-encoded stream, and shows in the browser's Now playing.
- **Android → My Settings: Look, Layout, Player** — theme (dark, AMOLED, light, system), accent, text size, cards,
  grid or list; bottom bar and its items, menu order and hidden pages, start page, library sort and page size; gestures,
  skip step, speed, orientation, quality, picture-in-picture, muted start, loop, autoplay, controls timeout. They belong
  to the device; general ones (default sort, related videos, resume playback, watched bar, chip colours, Radar sort,
  saved searches, toasts, language) are shared with your account and so with the browser. Your password can be
  changed there too.
- **Radar → What I watch: named rules.** Every rule has a **name** (empty = named after its parts), a **colour**, an
  **On** switch and its own section in a new list-and-editor layout, with **Duplicate**, move up/down and
  **Delete rule**, so rules that share some parts stay separate. Each rule is its own coloured chip on the Radar (with
  its count), and the videos it found carry its coloured chip on cards, in the table and on the sheet.

### Changed
- The Android app was rewritten around the server's JSON API (`Api`, `Session`, `Live`, `Playback`, `UiPrefs`);
  downloads, the app lock and signing are unchanged, so 4.4.0 installs over 4.3.x.
- A Radar combination rule is now a chip of its own, not one chip per part.

## [4.3.1] - 2026-12-26

### Fixed
- **The Release workflow's Android build failed before compiling anything:** Maven Central answered GitHub's runner
  with "429 Too Many Requests" (it rate-limits shared runners). The app's libraries now come from Google's mirror of
  Maven Central, with Maven Central only as the fallback, and a failed build is tried once more after a minute.

## [4.3.0] - 2026-12-26
<!-- summary: An Android app for phones, tablets and TV, a Radar that watches tags, uploaders and creators, PMVStash edits, WebP thumbnails, file names to your pattern and a setup wizard. -->

### Added
- **PMV Nexus for Android** — phones, tablets and Android TV (Android 8+). Sign in to your server and browse your
  library (search, thumbnails, how far you've watched); videos play in the device's own player, with **swipes for
  brightness (left) and volume (right)** on touch screens and the remote on a TV. **Downloads** keep videos on the
  device to watch offline (in the app's private folder, with Android's download notifications). An **app lock**: a
  PIN (stored only as a salted hash), fingerprint or face, lock-again delay, and hiding the app from recent apps and
  screenshots. Where you stop is saved on the server too, so the browser continues there. The APK is built by the
  Release workflow and attached to each release (README → Android app: signing with your own key).
- **Radar → What I watch** (per user): besides favourite performers, follow other performers, tags, uploaders and
  creators, or combinations (a performer *and* a tag…); **Never show** leaves out performers, tags, uploaders or
  creators. Favourites can be switched off. Each video says what it was found for (also a table column); performers
  you watch can be looked for on their own.
- **PMVStash → Suggest an edit…** for a matched video: what it has that its scene doesn't — performers and tags
  PMVStash knows, the PMVHaven address, the studio, a different title, date, description or length — reviewed and
  ticked by hand, with a note for the voters, then sent as an edit on PMVStash. Only the ticked parts change.
- **PMVStash → Send fingerprints of sure matches by themselves** (off by default): after each matching run, sure
  matches send their perceptual hash and OSHash (never MD5) to their scene, once. Drafts and edits are never sent by
  themselves.
- **Server Settings → PMVStash**, a tab of its own (its details and sending settings were under Performers).
- **Thumbnails as WebP:** new thumbnails are saved as WebP (about a third of the size); **Maintenance → Thumbnails**
  converts the ones you have (one job on Tasks, can be stopped).
- **File names to a pattern** (Server Settings → Download → File names): creator, creators, date, year, title,
  performers and site, with a live example; the default is the naming the app always used. **Maintenance → File
  names → Rename to the pattern** renames the library (with thumbnails, previews, details files and kept originals),
  as one job that can be stopped.
- **Setup wizard:** a new library offers a guided setup — site keys and accounts, downloads and playback,
  performers / Radar / PMVStash, upkeep — with the same settings as Server Settings (Server Settings → Setup wizard
  opens it again).
- **Release workflow:** builds the Android APK (signed with your key from the repository secrets) and sends
  Setup.exe and the APK to **VirusTotal** (secret `VIRUSTOTAL_API_KEY`), with each file's result and link in the
  release notes. Neither can stop the Windows release.

### Changed
- **Rename** names the video's files by the file name pattern.
- The Radar's notification says "new videos on your Radar" when it found videos for rules, not only favourites.

### Fixed
- **Change thumbnail → Revert** had nothing to go back to when the new thumbnail had the same file name as the old
  one (e.g. both JPEG): the old one is now always kept.

## [4.2.4] - 2026-12-24

### Fixed
- **Upload → Thumbnail: clicking a frame showed "e is not a function"** (the thumbnail was set anyway, but the
  "Thumbnail set" message failed).

### Changed
- **Frame times on thumbnail pictures read "MM:SS"**, and "HH:MM:SS" for frames an hour or more in — on the upload
  page (frames and slider) and in **Set thumbnail**.

## [4.2.3] - 2026-12-21

### Changed
- **The player's controls are no longer frosted (blurred).** A blur over a playing video is redrawn for every
  frame, which made big videos (4K, 60 fps) much harder on the graphics card, even with the controls faded
  out: about 30 % less graphics work in our test. The control bar stays see-through; its menus are now solid.
  Also gone from the player's small round buttons and the "Continued at…" chip.

### Fixed
- **Extensions' credentials were "not set" for the extension after the app started** (since 3.17.8), though
  **Server Settings → Credentials** showed them saved — e.g. Share did nothing. They worked again only until the
  next start after saving one. The credentials an extension adds are now seen right away.

## [4.2.2] - 2026-12-21

### Removed
- **The Reddit post workflow** (Actions → Reddit post, and the post the Release workflow wrote for every release): the
  post for r/PMV_Nexus is now written by hand for each tag, with an infographic, covering everything since the
  previous tag. Nothing in the app changes.

## [4.2.1] - 2026-12-21
<!-- summary: The Radar page no longer keeps the GPU busy -->

### Fixed
- **The Radar page kept the GPU busy** (about 40 % on a strong GPU with a video's details open, even before playing).
  The page behind the details was blurred, and a small pulsing dot under the player made the browser redo that
  full-screen blur on every frame (every video frame too, while playing). The blur and the pulse are gone — the page
  behind is darkened instead; with the details open and nothing moving, the browser now draws nothing.
- **Sorting, searching and filtering the Radar were heavy with many videos:** every card was animated out and in, the
  cards off screen were still laid out and painted, and hovering a card redrew its large glow on every frame. Now the
  cards just change, off-screen cards are skipped, and only the hover lift animates — in a test with 450 videos the
  browser did about a third of the work (layout about 20 times less).
- The other dialogs (and confirmations) no longer blur the page behind them either, for the same reason.

## [4.2.0] - 2026-12-20
<!-- summary: A richer Scheduler with a calendar, a Radar you can filter, sort and right-click, playlists as a library filter, a tighter sidebar -->

### Added
- **Scheduler: richer schedules.** Every day at **several times**; **on days of the week** (any days, several times
  each); **on days of the month** (29–31 run on the last day of shorter months); **every few hours only between two
  times** (an end before the start runs past midnight) and only on chosen days; **skip dates** (no runs on them, e.g.
  while you're away) for every schedule but One time, cron included. A schedule whose days are all skipped is refused.
- **Scheduler: three views** — the cards as before, a **table**, and a **monthly calendar**: what ran (solid, with how
  it ended: ✓ ✕ !) and what is due (dashed), coloured by job; click a day for its list. The view is remembered.
- **Radar: filters, sorting, a table and a right-click menu.** Search; uploaders, tags, length, quality, uploaded
  within, new / in your library / not in it, minimum rating, a favourite named in the title, and why it was hidden.
  Sorts by newest, oldest, found most recently, views, likes, rating, length, title or uploader. A **table view**
  (click a column to sort). Right-click a video (or ⋯, or the menu key) to **view** it, **add** it, **hide it with a
  reason** (Duplicate, Not a PMV, Not interested, your own words, or none), show it again, open it on PMVHaven or
  copy its link.
- **Library: In playlist.** Filters → **In playlist**: videos in any of the playlists you pick (yours, and the shared
  ones you can see), together with the other filters. Smart playlists, the Mosaic view and "add everything in this
  view" honour it too.
- **Sidebar:** a **Library · *machine name*** heading over Library, Discover and the rest, and both headings
  (that one and **Server**) now stand out. **My Settings → Appearance → Sidebar density** makes it 0–20 % tighter
  (10 % by default).
- **My Settings → Library → Filters background:** a little lighter (default), darker, a hint of the accent colour,
  like the other panels, or your own colour.
- **Sending to PMVStash — by hand, admins only, off until switched on** (Server Settings → Performers → **Sending to
  PMVStash**). A video PMVStash doesn't have gets **Submit to PMVStash…** in its PMVStash section (and on the new
  **Not found** list in Maintenance → PMVStash): PMVStash is looked up again first (perceptual hash, PMVHaven link,
  title) and a scene that may already be this video is offered instead; then the whole draft is shown for review —
  title, date, details (description and music list), PMVHaven address, studio (the creator), each performer (by their
  PMVStash id when linked here or found under exactly that name, otherwise by name, with their ThePornDB profile
  linked), each tag, the cover and the fingerprints (perceptual hash, OSHash, MD5) — every part with a tick. **Submit
  draft** sends it and opens it on PMVStash, where you finish and submit it; the video shows when it was sent and links
  the draft. A matched video can **Send my fingerprints…** to its scene. The settings choose what the review starts
  with ticked and whether the draft opens in a new tab. Nothing is sent automatically.

### Changed
- **The Radar's scope only sweeps while a look runs** (the daily one, Look now, or a one-performer look) and says
  what it's looking for; otherwise it stands still.

### Removed
- **The "RSS feed update (placeholder)" job type** (the Radar does what it was meant for). Jobs of that type are
  removed when the app starts.

### Fixed
- **A job without a next run** (its schedule couldn't be worked out) **was started every 30 seconds.** Now its next
  run is worked out again, and a schedule that never runs doesn't run.

## [4.1.1] - 2026-12-20
<!-- summary: No console window after the app restarts itself, and no reading the library every minute while idle -->

### Fixed
- **A console window opened and printed the log** after the app had restarted itself twice while idle (Server
  Settings → Background work → restart when idle above, 400 MB by default since 4.0.0). The first restart started
  the new copy with a setting meant only for the worker process, so it took itself for the console `python.exe`, and
  the next restart opened a console window for it (closing that window closed the app). The tray app now always
  starts again as `PMVNexus.exe` (or `pythonw.exe`) without that setting, and never with a window.
- **The library was read back into memory every minute while nobody used the app.** The tray icon's hover text
  (what's downloading or re-encoding, checked every 3 s) read the library right after the idle check had let it go.
  The hover text now leaves it alone when it isn't in memory — nothing is downloading or re-encoding then.

## [4.1.0] - 2026-12-19
<!-- summary: The Radar looks for one performer, reads titles too and plays in the library's player; a smoother Mosaic view -->

### Added
- **Look for one performer:** **Look for {name} now** on the Radar (with a performer picked at the top) and **Look on
  the Radar** on a favourite's performer page ask PMVHaven for that performer's videos in the Radar's days straight
  away (`/api/videos?stars=…`, newest first; up to 3 of the spellings favourited). It doesn't notify and
  doesn't change what the daily look has read. Only for your favourites; one look per performer at a time.
- **Names in the title or description count:** a video whose title or description has a favourite's whole name —
  exactly, "Angela White", never "Angel White", "Angela" or "White"; case and accents don't matter — is found even
  when PMVHaven doesn't list that performer. Other names count the same way (one-word ones of 6 letters or more). The
  card shows such names dashed ("in the title"), and the details list them under **Named in the title or
  description**.

### Changed
- **Radar videos play in the library's player** — the same controls and the same starting volume (the one you last
  used, or My Settings → Video page; 10 % by default) instead of the browser's own player at full volume. No 720p,
  download, search-this-frame, picture-in-picture or speed there; quality is chosen under the player, and switching
  it carries on from the same moment.
- **Radar videos no longer start by themselves.** My Settings → Radar → **Play when opened** is now off for everyone
  (a new setting; the old one, on by default, is ignored).
- **The Radar's notification** says how many new videos and for whom: "3 new videos with your favourite performers
  on the Radar" — "Aurora Vale 2 · Mira Stone 1". Switch it off for everyone (Server Settings → Radar →
  Notifications) or for yourself (My Settings → Notifications → Radar).
- **Mosaic view:** it glides freely when you fling or scroll it and stops where it stops (no more snapping to a
  poster); the preview plays only on the poster under the mouse (with the arrow keys or a TV remote: the one in the
  middle); **a click opens** the video (its page, or full screen — My Settings → Mosaic view → A click or Enter);
  Enter still opens the picked one. On a touch screen a tap picks a poster and a second tap opens it.
- **Mosaic view → "Plays it full screen" uses the library's player** (its starting volume instead of the browser's
  full volume, its controls, 720p and keyboard shortcuts; the time watched counts like on the video's page).

### Fixed
- **Mosaic view was heavy on the CPU and GPU.** It re-drew every poster on every frame, each with its own filter and
  shadow. Now only one layer moves and posters are added or removed only as rows and columns come into view, with
  no per-poster filters — about half the work in testing.

## [4.0.2] - 2026-12-19
<!-- summary: Radar videos now play, through your server when PMVHaven turns the browser away -->

### Fixed
- **Radar videos didn't play** ("PMVHaven's streams couldn't be played here"). PMVHaven's storage lets only
  pmvhaven.com's own pages load its streams (VLC isn't a web page, so it plays them), and the app's security policy
  only allowed a newly found storage server after a reload. The player now tries PMVHaven first and, when the
  browser isn't let in, plays the same streams and file **through your PMV Nexus server** — every quality, seeking
  included — and remembers that for this browser. **Server Settings → Radar → Play videos**: automatic (default),
  only straight from PMVHaven, or always through this server. "Original file" now plays PMVHaven's file itself
  (`videoUrl`) rather than its download link, which can need the API key.

## [4.0.1] - 2026-12-19
<!-- summary: The Radar now finds your favourites' new videos, Connections and Mosaic view, and the 720p fix -->

### Fixed
- **The Radar found nothing.** It searched PMVHaven per performer, and PMVHaven's performer filter answers nothing
  at all (not even for the exact spelling), so every look came back empty without an error. The Radar now reads
  PMVHaven's newest uploads (100 a page) and picks out those with favourites itself, matching names like the
  library does: case and accents don't matter ("Ellie Nova" finds PMVHaven's "Ellie nova"), and with **Other
  names** a favourite's profile aliases count too. The first look reads the whole window (plus 2 days for videos
  released after moderation); after that a look reads only what's new since the last one — usually one page. The
  whole window is read again when the favourites, the days or Other names change.
- **Turning off "Convert while watching" left ⚙ → 720p in players that were already open** until the page was
  reloaded. Saving the setting now updates open players right away.
- **The Radar's background stopped partway down the window** when there were few videos.

### Changed
- **Server Settings → Radar:** "Search pages per performer" and "Performers per run" are replaced by **Pages per
  look** (1–500, 100 uploads each, default 100). Values saved for the old settings are ignored.
- **The Radar says what it did:** the page shows what the last look read and found ("Read 1,240 uploads back to … ·
  3 with favourites", and when it stopped at the page limit), and says when it hasn't looked yet, with **Look
  now**. The log has a line per look with what was found for whom.
- **The Wall is now called Connections** (`/connections`), and **Poster wall is now Mosaic view** (`/mosaic`,
  **Mosaic** in the sidebar). The old addresses still work, and your settings for both stay as they were.
- README: the self-hosted badge is plain text.

## [4.0.0] - 2026-12-19
<!-- summary: Radar for new PMVHaven videos with your favourite performers, a poster wall, details written into the video files, and going back to an earlier version -->

### Added
- **Radar** (sidebar): new PMVHaven videos with your favourite performers (♥), from the last 7 days. A daily Scheduler
  job (**Radar: new videos with favourite performers**, 07:19) asks PMVHaven's public API about every user's
  favourites (with your key and the proxy when set) and keeps the videos that really list them, with their thumbnails
  and hover previews saved by the app (deleted once a video is downloaded or forgotten). Hovering a video plays its
  preview; **Add** on the card downloads it without opening it; clicking it **plays it straight from PMVHaven** in its
  own qualities or as the original file, with all its details; **Hide** takes it off your Radar. The page has its own
  colour scheme (teal, violet, lime or ocean) so it's never mistaken for your library; videos you've downloaded stay
  greyed out with the library's title and pictures and open in the library (or are left out). Everything is
  configurable under **Server Settings → Radar** (days 1–30, how long finds are kept, search pages and performers per
  run within limits, other names, shortest video, notifications, starting quality, keeping thumbnails and previews)
  and **My Settings → Radar** (colours, sort, hover previews, autoplay). A notification tells each user about new
  videos of their favourites once per run. New permission **Radar** (every user has it; an upgrade step adds it to the
  built-in "user" role).
- **Poster wall** (sidebar, and the last button of the library's layout switch): the library — with its search,
  filters and sort — as an endless wall of wide posters in every direction. Drag, fling, scroll or use the arrow keys;
  the poster in the middle shows its preview; Enter or a double-click opens it or plays it full screen; Filters and
  search on the wall itself. **My Settings → Poster wall**: size, shape, titles, preview delay, what Enter does, order,
  how many videos and speed.
- **Details in the video files**: title, performers, creators, date, tags, music, description and link are written
  into each file (MP4, M4V, MOV, MKV, WebM) for other players, file managers and media servers. Nothing is
  re-encoded — one checked copy replaces the file, keeping its date. New downloads and uploads get them right away
  (Server Settings → Download → Details in the video files, where you choose which details); the rest with
  **Maintenance → Details in the video files** or the Scheduler job **Write details into the video files**, which also
  rewrites files whose details changed. Re-encodes write them into the new file.
- **Going back to an earlier version**: **Roll back PMV Nexus** (Start menu) or `./install.sh --rollback` puts back
  the backup made just before an update and installs that version again (Windows: its Setup from the GitHub release,
  checked by SHA-256; Linux: its tag and `install.sh`). It runs on its own, so it works when the app doesn't start.
  The newest 3 backups made before updates are always kept. **Management → Backups → Go back to an earlier version**
  lists the choices.
- **Release posts on Telegram**: the Release workflow posts the release notes to a Telegram channel (secret
  `TELEGRAM_BOT_TOKEN`, variable `TELEGRAM_CHANNEL_ID`; skipped without them, never fails the release).
- **A Reddit post for every release**, to post by hand: on the release run's summary page and as its `reddit-post`
  artifact; **Actions → Reddit post** makes one for any version.
- README: a **Future plan** section, new screenshots and infographics.

### Changed
- **The app uses much less memory at rest.** The library and the performer tables aren't read at start any more, only
  when a page or a job first needs them (measured with 2,760 videos: about 80 MB after starting, was about 230 MB).
  Start-up looks only at the videos left mid-work, and the download queue checks the database before reading the
  library.
- **An idle app restarts itself above 400 MB by default** (Server Settings → Background work; was off). A value you
  saved before is kept. The start after such a restart skips the start-up checks (performer photos, faces,
  notifications), which their daily jobs still do.
- **Shared scenes can be stopped partway through the comparison**, which a big library spends most of its time on
  (it was only checked between the steps before and after it).
- **The player's 720p button is hidden while converting while watching is switched off** (Server Settings →
  Re-encode). A video the browser can't play still says so.
- The library toolbar's search box starts a little narrower, so the toolbar keeps to one row with the new button.

## [3.17.16] - 2026-12-12

### Added
- **Remove a name from every video** (Management → Names → **Remove**): for tags, performers and music. The name is
  taken off every video that has it and stays off videos downloaded, synced or repaired later (what **Not a performer**
  does on the Performers page). **Put back** on the **Removed** tab returns it to the videos it was taken off.

### Changed
- **Management → Names has tabs**: Tags / Performers / Music, and under them the names, **Possible typos**,
  **Spellings**, **Remembered fixes** and **Removed**, each with its count. The tabs are kept in the address.
  **Spellings** follows the tab you're on (it had its own Tags / Performers / Music switch).
- **Checking performer photos is much quicker on later runs.** Each saved photo's size and fingerprint, and every pair
  of photos already compared, are remembered (in `data/derived.db`, which can always be made again). Checking a
  performer again now reads and compares only new photos and new pairs; before, every kept photo was read and compared
  again (about a second per performer, measured with 12 photos, now next to nothing).
- **Photos fetched by address** (FansDB, StashDB, Babepedia, photos from a link, the sites' icons, learning faces) keep
  their connection open for the next photo from the same site, instead of a new connection per photo. Every request is
  still checked first (public addresses only), a kept connection is only reused for the same checked address, takes
  no cookies, and closes after a minute unused.
- **Release posts on Discord reach the servers that follow the channel**: when the release-notes or feed channel is an
  Announcement channel, the bot's post is now published there too (posting and publishing are separate steps on
  Discord; a failed publish never fails the release).

## [3.17.15] - 2026-12-12

### Fixed
- **Re-encodes reported "failed" after replacing the file** (`'NoneType' object has no attribute 'fileno'`): the
  worker process starts with `pythonw.exe` on Windows (no window), so it has no console output, and making the new
  file's perceptual hash needed one. The worker now gets a null device for it, and the hash no longer needs it.
- A perceptual hash that can't be made no longer fails the download, re-encode or repair it's part of: it's logged and
  Repair / update makes it later.
- FFmpeg / FFprobe started by the worker process (fingerprints, the duplicate scan's samples) could flash a black
  window on Windows: the worker now hides them like the app does.
- A job whose worker process ended under it (a crash, or stopped for the memory limit) is tried once more in a new
  worker process; stopping the worker also stops the FFmpeg it started. Learning faces from the sites' photos goes on
  past a photo that couldn't be read (tried again in a week), and a song scan treats a lost worker like Shazam being
  unavailable.
- Face pictures on the Faces pages are made in the app again (with Pillow), so they never wait behind a long job in
  the worker process.
- If OpenCV, numpy or shazamio is ever loaded into the app itself, the log says from where (a warning), so it can be
  fixed.

## [3.17.14] - 2026-12-12

### Fixed
- **The worker process couldn't start on Windows installs** ("[WinError 2] The system cannot find the file specified"):
  learning faces from the sites' photos, checking performer photos, reading faces and the other heavy jobs failed.
  The app runs in `.venv\Scripts\PMVNexus.exe` (so Task Manager shows "PMV Nexus"), and Python looked for a
  `PMVNexus.exe` in the Python folder to start the worker. It's now started with that Python's own `pythonw.exe`
  (no window), using the app's environment.
- If the worker process can't be started at all, a job now runs inside the app as before 3.17.13 (more memory, but it
  doesn't fail); starting the worker is tried again after 10 minutes. Monitoring says so.
- Learning faces from the sites' photos held the app up for a second or more at the start: it read each performer's
  site faces from the database one by one on the app's main loop. They're now read once, off the loop.

## [3.17.13] - 2026-12-12

### Changed
- **Memory: heavy jobs run in a worker process.** Reading faces, comparing performer photos, the duplicate scan's
  sampling and comparing, shared-scene hashing, video fingerprints (pHash) and Shazam lookups run in one separate
  process, started when a job needs it and closed a minute after its last job, giving back everything it used. The app
  itself no longer loads OpenCV, numpy or shazamio at all (82 MB instead of 129 MB before any data is loaded). With
  ~2,800 videos, a run of post-download jobs left the app at ~253 MB instead of ~440 MB in our test.
- **The library leaves memory when nobody uses the app.** After 10 minutes (Server Settings → Background work) with no
  page or extension using the app and nothing running or waiting (tasks, downloads, re-encodes, uploads, a video
  playing), the library and performer data leave memory and are read again from the database when needed (about a
  second, once). In our test: ~150 MB idle after a normal start, ~130 MB after downloads, from ~250–450 MB.
- **Management → Monitoring** (new tab): what the app is doing now, its memory (the app itself, the worker process,
  FFmpeg, the limit), whether the library is in memory, and the drives — moved out of Stats. **Stats** keeps the
  library ("The library", was "Now") and "Over time".

### Added
- **Memory limit** (Server Settings → Background work, default 2 GB, 0 = none, at least 400 MB): the app, its worker
  process and FFmpeg together. From 80 % new heavy steps wait (Tasks shows it); above it the worker process is stopped
  and its job is done again later — the app, downloads and pages go on.
- **Restart when idle** (same place, off by default): idle for 10 minutes and the app itself above the set size for 10
  more → it restarts itself (a few seconds, nothing is lost). Console and service starts now run the app under a small
  supervisor in run.py (~16 MB) that starts it again; the tray restarts itself.
- The hourly memory line in the log includes the worker process and FFmpeg.

## [3.17.12] - 2026-12-12

### Fixed
- **Memory after reading faces**: face detection read each photo at its full size, and the detector keeps working memory
  for the biggest photo it has read: one large performer photo (4000×6000) left the app ~1.5–1.8 GB bigger for good.
  Photos bigger than 1280 px are now shrunk before looking for faces (faces in them are still hundreds of pixels; video
  frames are smaller and read as before), which keeps it to a few hundred MB while faces are read.
- The face models and their working memory are unloaded when no face has been read for 2 minutes (loaded again in
  well under a second when needed).

### Added
- Memory is given back to the system once no task has run for a minute: Python's garbage is collected and the freed
  memory the libraries keep for later is returned (Windows and Linux). Nothing still in use is dropped.

## [3.17.11] - 2026-12-12

### Fixed
- **Memory**: the app kept far more memory than it needed while idle (with ~2,800 videos and ~2,600 performers it went
  from about 450 MB to about 250 MB in our test; bigger libraries saved more).
  - The performer photo check (30 s after every start, and daily) read every performer table again after each
    performer: now every 100 and at the end.
  - Reading the performer tables again (after links, photo changes, matching…) no longer reads and decodes every
    ThePornDB profile: unchanged ones are reused.
  - Only the parts of a ThePornDB profile the app uses are kept in memory (the database still keeps all of it).
  - The site's timeline frames of each video (for Change thumbnail and Video frames) are no longer kept in memory with
    the video: they're read when needed. At the first start they move out of the video rows by themselves; an older
    version started on this data afterwards just asks the site for them again.
- **Stats → Now**: the library, performers, faces and songs parts could stay empty on the first load until you
  switched views. They now show that they're loading, are tried again by themselves, and show an error with Try again
  if it keeps failing; a count that met the library changing at that moment is made again instead of failing.

### Added
- The log notes the app's memory 10 minutes after the start and then every hour (a warning above 1 GB).

## [3.17.10] - 2026-12-10

### Added
- **Prefer PMVStash's details** (Server Settings → Performers → PMVStash's details): title, description, upload date
  and/or creator from the matched scene instead of PMVHaven's, for every matched video — matches picked by hand, exact
  ones, and ones marked "Looks right". Your own edits still win; a sync doesn't undo it; undoing the match puts
  PMVHaven's back. The Upload page can choose otherwise for one upload ("Use PMVStash's:"); a value you chose yourself
  there stays yours.
- **PMVStash cover**: a video that isn't from PMVHaven gets the matched scene's cover as its thumbnail (on the same
  terms), unless you picked one; its own comes back when the match is undone. "Use the PMVStash cover" in Change
  thumbnail and in the upload's thumbnail step.
- **Library filter "On PMVStash"**: matched with a scene / not matched (also in smart playlists).

### Changed
- Library table view: no badges on the thumbnails (the columns show the same), and only the hover pop-up plays the
  preview (the row's own thumbnail stays still).

## [3.17.9] - 2026-12-10

### Added
- **Upload with a PMVStash scene**: the Upload page's link modes (now **From a link** / **Link + my details**) take a
  PMVStash scene instead of the PMVHaven link, or as well — for PMVs that aren't on PMVHaven.
  - Only the scene: when it links a PMVHaven video that's still there, that one is used too (as if both were given);
    otherwise the video is added as your own, with the scene's title, studio (as creator), date and description —
    or yours, when you choose them where they differ.
  - Both: they must be the same video.
  - The video is matched with the scene (as if picked on its page): the scene's tags and performers are added and its
    performers linked to their PMVStash profiles. A scene a library video is matched with already can't be used again.
  - With only a PMVHaven link, the new video is looked up on PMVStash right after (when it has a key).

## [3.17.8] - 2026-12-10

### Added
- **Not a performer** (Performers page → ⋮ on a performer not matched to any site): a name that isn't a performer (a
  singer tagged as one) is taken off every video, and off every video downloaded, synced or repaired later. Management
  → Names → **Removed from every video** lists them; **Put back** returns the name to the videos it was taken off.
- **Merge into…** on a performer's page: pick a performer you already have (matched ones first) — all of this
  performer's names become theirs in every video, remembered for later videos (the Management → Names merge).
- **Stall watchdog**: when the app doesn't answer for a second or more, the log says which part of the app held it up
  and for how long (“The app is held up … by: …”), so a slow spot on your library can be found.

### Fixed
- **The app stopped answering while “Matching videos with PMVStash” ran** (its task sat at 100 % meanwhile): linking
  the matched scenes' performers read every performer table again after each link, on the app's main loop — about
  0.2 s each with thousands of ThePornDB profiles, so hundreds of links held every page up for minutes. Measured with
  3,000 videos and 3,000 profiles: the slowest page request during the run went from 378 s to 0.16 s, and the run from
  8.5 to 2.2 minutes. The task now shows the linking step's own progress.
- The same kind of hold-up, found by going through the whole app:
  - the daily FansDB / StashDB name matching, refreshing linked profiles, the link pass, Babepedia links and the
    performer photo check read the performer tables once per performer — now once per run, or in a worker thread;
  - **Maintenance → Performers** (refreshed every 4 s) re-read and decrypted every saved API key thousands of times per
    refresh — 1.8 s with 2,200 names, now 0.05 s (the keys are kept until one is saved or the file changes);
  - **Sync with PMVHaven** saved every video with its own commit and rewrote its details file, all without letting the
    app answer — now 200 videos per commit, the files written in the background;
  - **Sync from files** read every details file in one go on the main loop — now in the background;
  - removing videos worked out every other video's file paths each time (a bulk removal: a minute on a big library) —
    now only when files are deleted, in the background; finished uploads are moved, downloads written and details
    files saved in the background too (a slow or busy disk no longer holds the app up).

## [3.17.7] - 2026-12-10

### Added
- **PMVStash** (pmvstash.org, a stash-box for PMVs): its own API key in Server Settings → Credentials.
  - **Videos matched with PMVStash scenes**: by themselves only by the video's PMVHaven link, or by PMVHaven's
    perceptual hash when exactly one scene is within 8 bits and the lengths agree. Anything less clear waits in
    **Management → Maintenance → PMVStash** and on the video's page (**To review**). Matches that aren't exact are
    applied and reported (one notification per run; **Looks right** / **Undo**). Daily System job **Match videos with
    PMVStash** (05:37), **Match now** / **Look again** in Maintenance.
  - A match **adds the scene's tags and performers** (not the ones you removed by hand, ever), fills an empty title,
    date, description or creator, and links the scene's performers to their PMVStash profiles by id (people only on
    PMVStash too). **Undo match** takes it all back and leaves the video alone.
  - Video page → **PMVStash**: the matched scene, **Find by title or scene address** (closest length first, hash
    difference shown) or a pasted scene address, **Look up now**.
  - **PMVStash as a performer site** next to ThePornDB, FansDB and StashDB (matching, review, photos, order of the
    sites, Stats).

### Changed
- Repair / update and Sync from files compare tags and performers with the site's own list (not counting what
  PMVStash added), so they don't report a change every time.

## [3.17.6] - 2026-12-07

### Added
- **Search every site at once** on a performer's page: one box above **Profiles on the sites** searches ThePornDB,
  FansDB and StashDB together (each site the name isn't linked on); each site's results open under its row.

### Changed
- **Match & refresh performers reads profiles again gradually.** Profiles older than the refresh time are read the
  oldest first, about twice a day's share per run (25 at least), so the ones matched together on the first pass no
  longer all come back on the same day each month. A ThePornDB profile read again whose photos are listed the same
  way no longer has all its photos read and compared again.

### Fixed
- **Performers page counts** now match the videos on the performer's page. A name merged in Management → Names
  with Remember ("DickForLily" → "DickForLilly") that came back on a later download or sync was listed on the page
  but not counted (and showed as a second entry); a video naming two of a profile's names counted twice.
- **Pickers:** the search box stays on top; results used to push it below them.
- **Untracked files** said it looked in two folders; it lists every folder it looks in now (performer photos, your
  own photos, playlist covers, generated files too).

## [3.17.5] - 2026-12-06

### Added
- **Leave performers out of Faces.** On a performer's page: **Leave out of Faces**, for someone whose face is hidden
  or changed in every photo (they'd only bring wrong suggestions). In the Faces settings: **Look for the faces of**
  Female / Male / Trans / Gender not given. For those left out, their photos aren't read, no more of their photos are
  fetched from the sites, and the faces kept for them and their waiting suggestions are removed right away (approved
  and rejected ones stay); the videos read so far are compared again without them.

## [3.17.4] - 2026-12-06

### Faster
- **Checking performer photos:** a photo's shape is read from its header before anything else (about 0.02 ms). A
  landscape photo -- never shown -- is no longer converted to WebP and saved first (about 0.2 s each) only to be
  deleted again. Matters most for a pass that looks at many photos, like the one after 3.17.1's square-photo change.
- **ThePornDB:** one kept-open connection for its API and its photos; every request and every photo used to open a
  new HTTPS connection.

### Added
- **Problem notifications resolve by themselves.** A notice about a problem that went away is kept as **Resolved**
  (greyed, out of the badge, still in the list): possible duplicates you merged, marked "not duplicates" or removed;
  a download, re-encode or repair that failed and later went through (or whose video you removed); low disk space
  once there's room again; a folder that couldn't be reached once it's back. It happens right when the problem is
  fixed, and "Checking notifications" (on Tasks; 60 s after start and daily as the Scheduler's **Check
  notifications**) catches anything fixed another way and notices from before this version. Notices of what
  happened (downloaded, backup made...) are never touched.
- **Animated videos** (Server Settings → Performers, **HMV** to begin with): videos with one of these tags have no
  real people in them, so Faces never reads them -- less work for every face scan. Faces found in them before are
  forgotten at the next scan, with their waiting suggestions (approved ones stay).

## [3.17.3] - 2026-12-06

### Fixed -- files that could be deleted
- **Remove** without "delete files" no longer deletes the details JSON, thumbnail and preview of a video that had been
  downloaded once and was being downloaded again (file missing -> Download again -> failed). For a video gone from the
  site that JSON was the only copy. Only a video that never finished its first download loses what was fetched for
  it, and a thumbnail you set yourself always stays. Remove never deletes a file another library video uses.
- **Remove with "delete files"** also deletes the site's thumbnail kept as "…_original" when you had set your own
  (it was left behind for Untracked files).
- **Re-encode:** the new file is checked before it replaces the original (a picture, the sound the original had, the
  same length within 2 s / 2 %). FFmpeg could end "successfully" with a cut-short file and the original was deleted.
- **Re-encode, keep the original:** an earlier "_old" copy is never overwritten (the next is "_old (2)"); on Windows
  that re-encode used to fail and leave its big "_temp" file behind. A failed swap now removes the "_temp" file.
- **Duplicates -> Swap:** a swap only finishes when the brought-back copy matches the other one; it's forgotten when
  the download fails, when either video is removed, or after 14 days. Before, a swap waited forever, and re-adding
  that video months later merged the kept copy away and deleted its file.

### Fixed -- data that could be damaged or lost
- A **settings file** that can't be read is moved aside (`settings_overrides.damaged-<time>.json`), the admins get a
  notification, and the log says so. It used to be ignored silently, and the next saved setting rewrote the file with
  only that one -- every other setting was gone. Two settings saved at the same moment both stay now.
- **Details JSON files** and the app's small state files (settings written at start-up, remembered backup folders,
  restore tests, a pending restore, folder relinking) are written whole or not at all, so a crash or power cut can't
  leave half a file.
- **Restore** writes each file beside the old one and swaps it in whole (a crash mid-restore left a half-written
  library.db), and an earlier restore's ".pre-restore" copy is kept as ".pre-restore-<date>" instead of overwritten.

### Fixed -- logging
- Every library job writes a log line when it starts and when it ends (how it ended, how long it took, its summary; a
  failure with its traceback). Before, a job that failed without logging itself left nothing behind once Tasks forgot
  it, and "See the log" could show nothing. Seekbar previews and video frames called the app closing a failure.
- Every backup the app deletes is logged by name (Delete on the Backups page, a job keeping its newest ones, copies in
  a job's folders). **Backups made by hand are never deleted by the app any more** -- they were pruned to the newest
  10 (`backup.keep`, a setting no page shows). Remove logs each file it deletes.

### Fixed -- jobs
- **Linking the sites to each other** runs only for performers with a link left to make. It used to walk every
  performer whose sites list any address at each start (minutes on Tasks) and repeat the same failing look-ups; one
  that fails is now tried again a week later (**Check the sites' links now** tries them all).
- A **performer photos folder** you set that can't be reached (a drive unplugged) no longer makes the photo check
  download every photo again into the default folder: photo work waits until it's back, and the admins get a
  notification (also for the own-photos and generated-files folders).
- **Uploads lost at a restart:** a file that had arrived but wasn't added yet is still deleted at start (uploads aren't
  kept over a restart), but its uploader now gets an **Upload lost** notification and the log names the file.
- **One-time start-up jobs** (filling in creators, 24 frames for vertical videos, placeholder frames) count as done
  only when nothing is left -- they were marked done before running, so closing the app meanwhile left them undone for
  good. One that keeps failing stops after 3 starts.
- A **re-encode** whose new file was already in place when the app closed counts as done at the next start (it was
  encoded a second time).
- Background work is held until it ends (Python could drop a task nobody held), and an error it ends with is logged.

### Faster -- matching performers on FansDB / StashDB
- **One connection per site is kept open** and reused; every request used to open a new HTTPS connection.
- **FansDB and StashDB are looked up at the same time** in "Match & refresh performers" (each still waits 1 second
  between its own requests); the first pass over a big library takes about half as long. Tasks shows both sites'
  progress together.
- **Refreshing linked FansDB / StashDB profiles** reads 25 profiles per request (findPerformers) instead of one
  request each -- the same answers, a 25th of the requests. A profile the site no longer has is named in the log.

### Fixed -- notifications
- **A badge with an empty list:** the badge counts every unread problem, but the list held only the newest 100
  notifications, so after a busy stretch (100+ "Downloaded" notices) an older unread warning wasn't in it and the
  Problems list opened empty. The list now always includes every unread problem.
- Reading, deleting or clearing notifications -- and a "new version" notice going away after an update -- now
  refresh every open page: other tabs and the other admins (who share the admins' notifications) kept a stale badge
  and list until the next new notification.

## [3.17.2] - 2026-12-06

### Fixed
- **"Checking performer photos" ran at every start** for a performer whose chosen photo (Choose photos) had lost
  its file while the site no longer gives that photo: it was tried again each time. Now it's tried again a week
  later, like the sites' photos.
- The check now says why it runs: its Tasks summary counts the performers not checked by the current photo rules yet,
  those with site photos not tried yet (or a failed one's week is over) and those with a chosen photo to make again;
  the log lists their names.

## [3.17.1] - 2026-12-06

### Added
- **Stop in the Find songs window:** ends the scan after the sample it's listening to (e.g. the first sample already
  found the song of the whole video). The songs heard so far stay, and so do songs waiting from an earlier scan.
  Stop on Tasks does the same for a video's own scan; for a video in a batch (Scheduler, Select → Find songs) only
  that video stops and the batch goes on.
- **Bigger photo when matching performers:** pointing at a candidate's photo in the site picker (Pick / Find… for
  ThePornDB, FansDB, StashDB) shows it bigger until you move away; on phones, hold it.

### Changed
- **Square performer photos are kept** — FansDB and StashDB often have only one photo, 400 × 400, which was left out
  as "not portrait", so the performer had no photo. Square photos are now shown whole in the 2:3 frame (Performers
  page, photos panel); landscape ones are still left out (now called **Landscape** in Choose photos). The first start
  of 3.17.1 checks performer photos once and looks again at the ones left out before.

## [3.17.0] - 2026-12-05

### Added
- **Upload with a PMVHaven link** — for videos you downloaded before you had the app. **Details** on the Upload page:
  **Type them** (as before), **From a PMVHaven link** (Look up shows the site's details; the file becomes that
  PMVHaven video — its id, link and details, named and saved like a download, synced and repaired like one, date
  acquired = the file's date), or **PMVHaven link + my details** (your performers, tags, music and flags are added to
  the site's; a title, creator, upload date or description that differs is shown side by side to pick Mine or
  PMVHaven per field, or all at once, before the upload starts). What you keep over the site's stays through syncs
  and repairs; **Edit details** can set a kept description or upload date back to the site's. A video the library
  already has is refused (a failed download of it is replaced).
- **Check technical details** (Maintenance): every video's codec, resolution, size and duration read from its file
  again and corrected where the library has them wrong (also in the details JSON) — on Tasks, stoppable. It also runs
  by itself after every backup.
- **Find faces** for the videos picked in the Library (one Finding faces on Tasks).
- **Go to page**: a page box on the page bar (Library, Performers) when some pages are hidden behind "…".
- **ThePornDB, FansDB and StashDB work the same way.** Every site you have an API key for is searched by name in the
  daily job (one exact name or alias → linked, several → a review list per site, none → not found); the performer's
  page has **Profiles on the sites** with the same Refresh / Wrong person? / Unlink / Find… for each;
  Maintenance → Performers counts and lists each site. Unlinking leaves the name alone on that site until you pick one
  by hand. **Server Settings → Performers → Order of the sites** decides whose details win a tie and whose photos
  come first. The job also runs with only a FansDB or StashDB key. Babepedia keeps its own panel.
- **Playlists page:** ▶ plays a playlist right there (in order or shuffled — **My Settings → Video page → Playing a
  playlist**), ⋮ has its options (play, open, edit, cover, delete), a badge shows how long all its videos run, and the
  cover is 4 random videos of it.
- **Playlist page:** creators (with "uploaded by"), performers and tags like the library; a visible × to remove a
  video; also in the play queue beside the player, which can now be folded up (remembered).
- **Playlist names are unique** per user (any kind or visibility, case and spaces ignored): a taken name offers to
  open that playlist, or — when adding videos to a new one — to add them to it or pick another name.
- **Stuck playback is recovered:** a playing video whose time hasn't moved for 12 s is loaded again where it was
  (twice); then a playlist moves on to the next video.

### Changed
- "Repair / update" is written the same way everywhere (it was also "Repair/Update" and "repair/update").
- Performers page filters: **Everyone / Matched / Not matched** (any of ThePornDB, FansDB, StashDB) instead of
  On / Not on ThePornDB; the profile page says which sites a performer is matched on.

### Fixed
- **A video's one-time player steps could act on the next video:** when a playlist moved on before a video had
  loaded, its pending start time / volume / autoplay were applied to the next one.
- Making or renaming a playlist answered with the videos' server paths for users who aren't the admin.
- **Repair kept wrong technical details:** it only read them from the file when one was missing, so details that
  described another file — a re-encoded video's original, after a restore from an older backup — stayed. Repair now
  always compares them with the file and corrects what differs.

## [3.16.0] - 2026-12-01

### Added
- **Stats in two tabs.** **Now**: what's running, **Drives** — every drive with a folder of the app on it (the app
  itself, database, videos, cache, generated files, both performer photo folders, backups, logs), grouped per drive
  with its free space and which folders are on it —, the library's make-up, and new sections for **Performers**
  (videos with and without performers, how many are linked to ThePornDB / FansDB / StashDB / Babepedia, with photos),
  **Faces** (videos read, faces found, approved by you or by the app, Not them, waiting, and how often a decided
  suggestion was right) and **Songs** (videos with and without music, videos listened to, songs heard, added,
  dismissed and waiting, by Shazam / Gemini). **Over time**: the charts as before, and free disk space per drive, each
  in its own colour, as % free or GB (the daily snapshot now records every drive; older snapshots count for the
  download folder's drive).
- **Backups folder** in Server Settings → Download → Folders (was only in config.yaml). Moving takes only backup files
  and never overwrites; the old folder stays listed on the Backups page.

### Changed
- **Choose photos:** after you save your choice, the photos the app had chosen by itself for that performer (from
  every site) are deleted; **Back to automatic** gets them again, as a job on Tasks ("Getting the photos of …").
- The pictures fetched while choosing are kept only while the window is open (a hidden folder of the cache), deleted
  when you close it; anything left is removed at the next start (on Tasks).

### Fixed
- **Missing face pictures under Approved / Not them:** when a video's pictures were read again (Find faces, new
  seekbar previews or frames), the matches you had decided kept pointing at faces the video didn't have any more —
  approved ones always, because their performer is on the video then. They now get that performer's face in the
  video; the ones already affected are repaired by a one-time comparison at start (Finding faces, on Tasks).
- **Untracked files listed the pictures of Choose photos** (`cache\photo-choices`); that folder is removed (only its
  pictures) at the next start.
- A relative path for an app folder (performer photos, generated files) is refused instead of being taken relative
  to wherever the app was started.

## [3.15.2] - 2026-11-30

### Fixed
- **Choose photos showed at most 30 of ThePornDB's photos** of a performer (the number the automatic choice looks at).
  It now lists all of them (with FansDB's, StashDB's and Babepedia's, up to 400); the pictures load as you scroll.

## [3.15.1] - 2026-11-30

### Fixed
- **The app was slow after updating to 3.15.0, with nothing on Tasks:** the first linking of the sites to each other
  ran unseen and, for every new FansDB / StashDB link, downloaded and checked its photos right away. Now every piece
  of background work shows on Tasks: **Linking the sites to each other** (progress, Stop, a result such as
  "12 Babepedia, 3 FansDB linked") only links and pauses a little between performers; the new links' photos are fetched
  by **Checking performer photos** afterwards. **Reading Babepedia pages**, the reading right after you link a page,
  **Checking performer photos** and **Learning faces from the sites' photos** (also inside the daily performer job),
  removing old backups made before updates, adding pre-3.13.0 face approvals, finishing a duplicates swap, and the
  one-time checks of creators and placeholder video frames are on Tasks too.
- **Babepedia links weren't recognised** when a site wrote them differently: with plain spaces in the name
  (`…/babe/Roxie Sinner`), without `https://`, or for the mobile site (`m.babepedia.com`).

### Added
- **Check the sites' links now** in Management → Maintenance → Performers: links the pages the sites list, then reads
  the Babepedia pages due and checks the photos — each step on Tasks.
- On a performer's page, the Babepedia panel shows a page the other sites list for them (**Link it**) when it isn't
  linked yet (not after you unlinked it).

## [3.15.0] - 2026-11-30

### Added
- **Choose photos** on a performer's page: every photo ThePornDB, FansDB, StashDB and Babepedia have for them, with what
  the app thought of each. Pick up to 10, in your order, and drag / resize a 2:3 frame to set the part shown (so a
  landscape photo can be used too). Once saved, the app leaves that performer's photos alone; **Back to automatic**
  returns to its own choice. The cropped photos are kept with your own photos (in every backup); one that goes missing
  is made again from its address. The pictures shown while choosing come through the server, only from the addresses
  the sites list for that performer.
- **Faces learn from all the sites' photos**, not just the 10 shown: each photo with one sharp face adds that face
  (the photo isn't kept). Faces that don't look like the rest are left out. New settings under Faces → Performer
  photos: learn from the sites' photos (on), compare with at most 50 faces per performer, the sharpness line.
- **The sites link each other by themselves:** a FansDB / StashDB page listed by ThePornDB (or the other way round)
  is linked when a performer is linked, with the daily job and at start. A site you unlinked isn't linked again by
  itself; names you left without a ThePornDB profile and profiles you split a name off stay that way.
- **Babepedia** for performers linked to their Babepedia page (pasted on their page, or listed by another site): the
  app reads that public page and its galleries (only galleries of that performer alone) for photos: all of them for
  Faces and Choose photos, the portrait ones to fill up to 10 photos after the other sites. It asks politely (honest
  user agent, robots.txt, a few seconds between pages, no sign-in). If Babepedia asks for a browser check, it isn't
  bypassed: the page shows "Babepedia didn't answer (it asked for a browser check)" and it's tried again a day later.

### Changed
- **Terms of use / disclaimer** (also in Setup): the app uses the sites' official APIs, with one exception — Babepedia,
  which has none: for linked performers it reads that public page and its galleries, without signing in. It doesn't
  bypass paywalls, DRM, logins or other access controls (for example a site's bot check).
- The performer page's **FansDB / StashDB** button is now **FansDB / StashDB / Babepedia**.

## [3.14.1] - 2026-11-30

### Added
- **Find faces** in a video's menu (people who manage performers, with Faces on): reads that video again and compares
  it now, or right after a Finding faces that's running. **Faces found** under the video shows it working, then when
  it was read, how many faces it has and who may be in it (or that nobody is left to suggest).

### Fixed
- **Find faces stopped with "too many values to unpack"** when a performer whose photos were read before got new or
  changed photos (since 3.12.0; 3.14.0's photo check changes many). The new photos are read and the scan carries on.
- **The photo slideshow went back to the first photo** whenever any performer changed (the page reloads the profile:
  the 3.14.0 photo check and Faces do that often). It now stays on the photo you're on, and once you move by hand it
  stops changing by itself until you leave the page.
- **The same performer photo twice, one cropped in a bit:** 3.14.0 only caught the same photo at another size or
  quality. A crop, zoom or shift of a photo already shown is now left out too (OpenCV feature points that map one onto
  the other, then the pixels where they overlap compared part by part, so another photo of the same shoot isn't). The
  next start checks every performer's site photos once more (**Checking performer photos** on Tasks; faces aren't
  counted again) and removes the crops, filling the gaps from the sites' other photos.
- **A Finding faces asked for right after another one started was lost** (since 3.12.0): it now runs after it.

## [3.14.0] - 2026-11-29

### Added
- **The Wall: Tags.** A switch at the top (**Performers / Tags**) shows the library's tags instead of performers: each
  tag is a label sized by its number of videos, lines join tags on the same videos, a click puts a tag in the middle
  with its videos (**Also their other tags**, **Most often together with**, **In the library**, Random). Tags on more
  than half of the videos (they'd join everything) and on fewer than 3 videos are left out and the first are listed
  in the panel; both are set in **My Settings → The Wall → Tags**. The address keeps the mode and the tag
  (`/wall?by=tags&tag=…`). **My Settings → The Wall → Starts with**: the one used last, performers or tags.
- **Pages on the Performers page** instead of **Show more**: page numbers above and below the cards, **Per page**
  (60 / 120 / 240 / 480, default 120, remembered for you), and the page and the search in the address, so Back from a
  performer returns to the same page.
- **Performer photos from ThePornDB, FansDB and StashDB together**, up to 10: ThePornDB's first (now looked for among
  its main image and up to 30 posters, not only the first 10), then FansDB's, then StashDB's. A small badge on each
  photo shows the site it came from (the site's own icon, fetched once; its name when there's none).
- **Photo rules:** only portrait photos are kept; a photo that looks like one already shown (from any site, or one of
  your own; about 90 % alike or more) is left out; with the face models, a photo with two or more faces is left out
  too (a performer's faces for Faces must be theirs). Decisions are remembered (no downloading again); a failed
  download is tried again after a week.
- **Checking performer photos** (Tasks, once at the first start, can be stopped): every performer's site photos by
  these rules -- landscape / square photos, duplicates and photos with two faces are removed, and the gaps filled from
  the sites' other photos. Photos you added yourself are never removed.

### Changed
- **Performer details: what most sites say.** With FansDB / StashDB linked, each detail shows the value most of the
  sites give (e.g. "34H-27-42" from two sites over "34H-42-27" from one; "H" over "34H"; "Other" doesn't count; a tie
  goes to ThePornDB). The Performers page's filters use the same values. The side-by-side **The sites compared** table
  (3.12.0) is removed.
- **The photo slideshow:** while dragging, the next (or previous) photo comes in beside the current one (it used to
  show black until you let go), and a swipe slides it in; bigger dots (always one row) and arrows.
- A performer not on ThePornDB gets up to 10 photos from its FansDB / StashDB links (was 5 per link), by the same rules.
- **The Wall's 2D view is off by default**: the 3D / 2D switch shows only with **My Settings → The Wall → 2D view**
  on. A browser that can't draw 3D still gets the flat view, with a note saying why.

## [3.13.0] - 2026-11-28

### Added
- **A backup before installing an update.** Setup.exe, `install.sh` and `install.bat` back up the library before they
  install an update, with the installed version's own code: the database, the settings, the installed languages,
  your own performer photos and the playlist covers (encrypted when a backup password is set; checked after it's
  written). If it can't be made, the installer says why and asks whether to go on (No by default). Listed under
  Management → Backups as "before installing an update"; the app deletes them after **90 days** (a setting there, 1 to
  3650, with a switch to stop making them). Only those backups, and only from the backups folder, are ever deleted by
  this.
- **Faces, much more configurable:** a margin (how much closer a face must be to one performer than to anyone else),
  at most N suggestions per video, enlarging small pictures before reading, the smallest face in performer photos
  and how many photos are read per performer.
- **Faces page:** search, **sort** (score, performer, video, when found / decided, faces, time in the video,
  ascending or descending), **pages** (« ‹ Page n of N ›), **Approve this page / Not them: this page**, **Remove all
  below** a score, much **bigger pictures** (the face found next to the performer's photo; click it for the whole
  picture with the face marked) and **where in the video** the face is ("at 1:00" opens the video there). A link on a
  performer's page shows only their matches.
- **My Settings → Faces:** matches per page, picture size, hide matches below a score (only for you), the sort; and
  for the video page: Faces found closed (default), open or hidden, and how many at a time.
- **My Settings → Video page → Shares scenes with:** closed (default), open or hidden.
- A video link with `?t=` (seconds) opens the video at that moment.

### Changed
- **Approving a face match adds the performer to the video's performers** (like Edit details, so syncs and repairs
  keep them; marked ☺ on the video's page) instead of a separate "Recognised by face" list. Undo or Not them takes the
  performer off again — only when the approval added them. Approvals made with 3.12.x are added to their videos once,
  at the first start.
- **Far fewer, better face suggestions.** Each face counts for one performer only (the one it looks most like, by a
  margin); faces of performers a video already lists suggest nobody else; at most 3 per video; suggested from a score
  of 45 (was 36). The first start compares the faces found so far again, and the waiting suggestions that no longer
  qualify are removed (one library had 200,000 from 300 videos). Approved and Not them stay as they are.
- On the video page, **Faces found** (people with the Performers permission) shows only the waiting matches, in pages,
  closed until clicked.

## [3.12.1] - 2026-11-28

### Fixed
- **A video gone from PMVHaven is recognised by Repair/Update**, not only by Sync with PMVHaven. When the site clearly
  answers that it doesn't have the video (HTTP 404 / 410, or "not found"), asked twice, the video is marked 💀 gone
  from PMVHaven, what's missing is made from your file, and the repair ends as done ("marked as gone from the site").
  A site that can't be reached, a server error, "too many requests" or a refused (private) video never marks it; the
  repair then fails with that reason instead of one message for everything. The mark clears itself when a later sync
  or repair finds the video on the site again. No file is touched.
- The video page shows "gone from PMVHaven" for every video marked so — before, only for videos that had a details
  file.
- A video without any details (description, performers, tags, music) says **No details available**, with what can be
  done (Repair/Update, or Edit details), instead of an empty box.

### Added
- `install.bat` says what an update will change in the library before going on, like `install.sh` and Setup
  (stops when the library was used by a newer version).

## [3.12.0] - 2026-11-28

### Added
- **Faces** (Management → Faces): performers recognised in videos by their face, **completely offline** (OpenCV's
  YuNet face detector and SFace recognizer; the two model files come with Setup.exe and `install.sh`, a git checkout
  gets them with `python -m Tools.get_face_models`, checked by SHA-256). The faces in each video's seekbar previews,
  thumbnail and frames are compared with the photos of the performers in your library (ThePornDB's, the sites' and
  your own). A match waits for you: **Approve**, **Not them** (never suggested again for that video) or, later,
  **Undo**; **Approve all with a score of N or more** in one go. Approved matches show as **Recognised by face** on the
  video's page and on the performer's page; the video's own performers are never changed. Off until switched on;
  everything is a setting (which pictures, every n-th seekbar picture, smallest face, detector certainty, faces kept
  per video, the score to suggest from, the score to approve by itself — 100 = never — and how many faces must look
  alike). New videos are read by themselves after their seekbar previews or frames are made. Faces found are kept in
  `data/derived.db`; your decisions in the library database.
- **A performer can be linked to ThePornDB, FansDB and StashDB at once**, with photos from all of them: FansDB's and
  StashDB's photos are shown after ThePornDB's until the 10 site photos are reached (a photo that's the same as one
  already shown is skipped). Links made before this get their photos at the next **Match & refresh performers** run.
  **The sites compared:** a performer on more than one site gets a table of what each one says (name, gender,
  birthday, height, measurements, hair, eyes, tattoos …), the details they disagree on first and marked.
- **Background work takes turns** (Server Settings → **Background work**): heavy steps — seekbar previews,
  fingerprints, the duplicate scan, re-encodes, repairs, uploads being converted, backups, folder moves, faces — share
  one CPU slot and one disk slot (reading whole files counts too; both configurable), video by video, by priority:
  converting a video for watching first (new heavy steps wait while it runs), then what you started for one video,
  then library jobs, then automatic follow-ups. Background FFmpeg runs at low CPU and disk priority on at most a
  **CPU share** of the cores (default 50 %). **Tasks** shows what each one waits for ("Waiting for the CPU · … is using
  it") and a **Sharing the computer** panel; its sections are now **Library jobs** and **Videos being worked on**.
- **Duplicates → Merged** and **Not duplicates** tabs: every copy removed as a duplicate, with the video it was merged
  into, can be brought back — from its file when that's still in the download folder, otherwise downloaded again while
  the site still has it. **Server Settings → Duplicate scan → Switching a merged pair**: *Get it back* (keep both; the
  pair isn't found again), *Swap* (keep it instead of the other one: the other is merged into it once it's back) or
  *Ask each time*. Groups marked Not duplicates can be shown again.
- **Folders of their own** (Server Settings → Download): performer photos from the sites, your own performer photos,
  and **generated files** (seekbar previews, video frames, the pieces of a conversion for watching; default: in the
  cache folder as before). Changing one moves what's there as a job on Tasks; a file already in the new folder is
  never overwritten. **Untracked files** also checks these folders and playlist covers; your own photos and covers are
  marked "can't be downloaded again".
- **Safe upgrades:** changes a new version makes to the library run as numbered steps, after a copy of the database
  (`data/backups/before-upgrade`, the last 3 kept). A long step shows an **Upgrading** screen until it's done.
  Setup.exe and `install.sh` say beforehand what an update will change and about how long it takes, and stop when the
  library was used by a newer version (an older app never opens it; `PMV_ALLOW_OLDER_APP=1` overrides). **Help →
  About** lists the steps a library went through (admins). A GitHub check (`.github/workflows/upgrades.yml`,
  `Tools/upgrade_ci.py`) opens libraries made by 3.6.0, the newest release and the previous commit.
- **A second database, `data/derived.db`**, for what can be made again (shared-scene fingerprints, faces): long jobs
  writing there no longer make the main database wait, and the main database and its backups stay small. The first
  start moves the shared-scene tables there (upgrade step "derived_db"). Backups have it as an optional part.

### Changed
- **Merging duplicates never deletes a file another video still uses**, and moves the removed copy's watch positions
  and watch history to the kept one.
- Settings are saved whole or not at all (a crash mid-save can't leave half a settings file); a folder setting that
  can't be used falls back to its default instead of stopping the app.

## [3.11.5] - 2026-11-28

### Changed
- **The update check looks at published GitHub Releases** (a pushed `vX.Y.Z` tag), not at the `VERSION` file on the
  main branch: commits and test builds of the Release workflow no longer count as a new version, and neither do
  drafts or pre-releases. When several releases are newer, it points to the newest.

### Added
- **A highlighted "New version" notification** for admins, at the top of the bell (in both lists) and counted on its
  badge, with **See what's new and download** opening that release's page. It's made once per release (deleting it
  doesn't bring it back the next day), replaced when a newer release comes out, and removed by itself once the app
  has that version. Help → About links to the release too and says how many releases are newer.
- A failed check keeps what the last good one found.

## [3.11.4] - 2026-11-28

### Fixed
- **After a rename, the video page's player stayed empty** (the file had to be let go of to rename it, and nothing
  started it again). It now comes back by itself at the same moment, playing if it was, in the page or the
  mini-player, with its playlist.
- Renaming to the same name (or a change of upper/lower case only) said "A file with that name already exists".

### Changed
- A renamed video's files keep the download's naming: `<creator> - <date> - <new title> [<id>]` (3.11.2 gave them
  only `<new title> [<id>]`).

## [3.11.3] - 2026-11-28

### Added
- **Notifications can be deleted one at a time:** the ✕ on a notification (shown on hover; always on touch screens).
  **Clear** still deletes them all.

## [3.11.2] - 2026-11-28

### Fixed
- **Long titles cut the video id off the end of file names** (`… Flashing Warning [6af773f5e000aa9.mp4`): names were
  cut at 120 characters as a whole. Now the title is shortened instead, ending in `...`, so `[<id>]` is always
  complete (`… just gimme more Fla... [6af773f5e000aa928fba901e].mp4`). Applies to new downloads, their thumbnail,
  preview and details files, uploads, and renamed videos.
- Files named before this with a cut-off id are recognised when one library video's id starts that way: in Untracked
  files (link back, older copy, never deleted when they're the video's own) and in Check video files. Untracked
  videos whose cut-off id matches no library video are marked "video id cut off" (they can't be looked up on the site).

### Changed
- Renaming a video keeps its id at the end of the file name (`<new title> [<id>]`); before, the file got only the
  new title, and a lost video file could no longer be matched to its video.

## [3.11.1] - 2026-11-28

### Fixed
- **Repair/Update left a video's details JSON behind as "untracked"** when the file's name didn't match the video's
  (e.g. a video first fetched while the site had no uploader name, saved as `unknown/- <date> - <title> [id].json`):
  it wrote a new JSON under the video's name and moved over to it. It now updates the video's own JSON. A download
  does the same with the JSON written when the details were fetched. A new JSON is recorded the moment it's
  written, and a failure while reading it is logged with its details.

### Added
- **Untracked files:** a thumbnail, preview, details JSON or funscript carrying a library video's id is marked:
  "the library video has none — link back" (Link back gives it to the video; Delete skips it), or "older copy — the
  video uses another" (safe to delete).

## [3.11.0] - 2026-11-28

### Added
- **Maintenance → Check video files:** checks every downloaded video's file — there, not empty, readable by ffprobe
  (**Thorough**: read through and partly decoded, finds cut-off and damaged files). A missing file is looked for in
  the download folder (moved: same name elsewhere; renamed: its video id in the name; a re-encode's `…_old` copy) and
  can be linked back; the others can be downloaded again, keeping their details. Nothing is deleted or moved. One job
  on Tasks, also on the Scheduler; the last result is kept.
- **Download again** on the page of a video whose file is missing (instead of a player that can't play).
- **Untracked files → Link back:** a file with the id of a library video whose own file is missing is marked as
  such and can be linked back to it.

### Fixed
- **Add videos with a link already in the library did nothing but said "Added".** When that video's file is missing
  or empty it's now downloaded again; otherwise the window says what it found (already in the library, merged as a
  duplicate, on its way already, not on the site any more).
- **Untracked files called the file of a library video whose own file is missing "already in the library"**, which
  read like a spare copy that's safe to delete. It's now "the library's file is missing — link back", and Delete
  selected refuses such files, as well as files being added to the library at that moment.
- The Untracked files list showed videos that were just added until it was scanned again; it's read again once
  Add to the library is done.
- Repair/Update of a video whose file is missing points to Download again / Check video files.

### Changed
- Every file deleted from Untracked files is written to the log by name.

## [3.10.0] - 2026-11-28

### Added
- **Maintenance → Untracked files → Add to the library:** videos the app downloaded keep their PMVHaven video id in
  their name; when the library lost track of them (an older backup restored, a lost database), they're marked "can
  be added" and come back **without downloading them again** — details from the site, the file left where it is,
  leftover thumbnail / preview / details JSON / funscript of the same video linked again, the rest made by
  Repair/Update. Videos the site no longer has are added from their file name and old details. One job on Tasks.

### Changed
- Repair/Update of a video that's gone from the site makes its missing thumbnail and preview from the file (like for
  an upload) instead of failing.

### Fixed
- The guide said that adding a lost video's link again picks up the existing file; it downloads it again.

## [3.9.4] - 2026-11-28

### Changed
- **The Wall: "Pick for me" is now "Random".** Its way there is calmer: the picked video lights up with a pulsing glow,
  The Wall flies to it and zooms in, then the video opens — it no longer hops between other videos first. The settings
  are now "Random picks" (the first choice reads "Any of them, at random") and "Show the way there".
- **The Wall: the hover preview's title** is written on the video for small previews too, like on the big ones
  (My Settings → The Wall → Title: "Under the video" for the old look).

## [3.9.3] - 2026-11-27

### Added
- **The Wall: video details in the side panel** — a preview on pointing at the picture, creators, **Open the video** /
  **New tab**, length, quality, file size, codec, rating, views, likes, uploaded and added dates, your plays and how much
  you watched, tags, music and description (choose which in My Settings → The Wall).
- **The Wall: double-click** a video to open it in this tab or a new one (a performer: their profile) — My Settings →
  The Wall → Double-click; by default it does nothing more than a click.
- **The Wall: the hover preview grows with the picture** — a picture shown bigger than the preview size plays its
  preview right on it, at its size (can be turned off).
- **The Wall: sideways scrolling** (touchpads, tilt wheels) moves it sideways.

### Changed
- **The Wall: arrow keys fly** by default — ↑ ↓ forward and back (like the mouse wheel), ← → sideways. My Settings →
  The Wall → Arrow keys can set them to slide in all four directions (3.9.2's way) or to turn; Shift gives turning.
- **The Wall: "Moving speed (3D)"** is now in % of the pointer's way (100 % = the pictures follow the pointer).

### Fixed
- **The Wall (3D): dragging stepped** instead of flowing (the turning followed the mouse in whole-pixel jumps). The page
  now moves it itself: smoothly however slowly you drag, gliding on after you let go.

## [3.9.2] - 2026-11-27

### Added
- **The Wall in the sidebar** (under Performers).
- **The Wall: zoom you control** — the mouse wheel zooms 1 % a step by default (Shift: five times as much), smoothly
  and, in 2D, towards the mouse; **+** / **−** / **0** on the keyboard; and in the bar **−**, a zoom slider, **+**, the
  zoom in % (100 % = everything fits) and **Fit**.
- **The Wall: arrow keys** move it while held; in 3D, Shift + arrow keys turn it.
- **My Settings → The Wall** now sets nearly every part of it: what it opens in, starting zoom, side panel, starting
  "Shared videos at least" and "Also who they're with", videos around a performer (50–1000), zoom per wheel step,
  turning / moving speed, glide, arrow-key speed, size of dots and pictures, picture detail, line strength, video
  titles in 2D, background, hover previews (on/off, wait, size), and Pick for me.

### Changed
- "The wall" is now called **The Wall** everywhere.

### Fixed
- The Wall's mouse-wheel zoom jumped about a quarter at every step (the graph library's own zoom kept going after each
  step), so it went from everything too small to one picture larger than the screen.

## [3.9.1] - 2026-11-27

### Added
- **The wall → Pick for me** (when a performer is in the middle): opens one of their videos — random, one you haven't
  watched, one of your Favorites, the one you watch most, highest rated, most viewed / liked on the site, or newest
  (**My Settings → The wall**). Pressing it again gives another one. An animation looks through the videos, locks on,
  zooms in and grows the picture into the video page's player; it can be turned off, made 2–12 s long, and skipped
  with a click, Esc or **Skip**.
- **The wall:** pointing at a video plays its preview (muted, like the library); a **?** button explains how to use it
  (it opens by itself the first time).

### Changed
- **The wall:** 3D turns freely in every direction (also over the top) and glides to a stop; dragging always moves the
  view — a dot can no longer be dragged away, which pulled everything linked to it along. Pictures are drawn from small
  copies, so hundreds of thumbnails stay smooth. The panel no longer lists a performer's video titles (the library
  does); **Most often with** stays.

## [3.9.0] - 2026-11-27

### Added
- **Library → Select → Redo Frames:** takes the video frames under the player again for every picked video, one after
  another on Tasks (a video someone is watching still goes first). **Select all {n}** picks every result of the current
  search and filters, up to 5,000 — e.g. all vertical videos.
- **FansDB and StashDB**, searched by hand from a performer's page (**FansDB / StashDB**); ThePornDB stays the automatic
  match. Each site has its own API key and GraphQL address under **Server Settings → Credentials**. Linking a performer
  not on ThePornDB fills the details nobody typed in, adds their links, sets the placeholder's gender and saves up to 5
  of their photos; on a ThePornDB profile it adds their page, links and what ThePornDB leaves empty. **Refresh** and
  **Unlink** on the same panel.
- **Details typed in for performers not on ThePornDB** (**Edit details** on their page): other names, birthday,
  birthplace, nationality, ethnicity, hair, eyes, height, weight, measurements, cup size, enhanced, tattoos, piercings,
  active years, a bio and up to 20 links to their pages. They show like a profile's and count for the Performers
  page's filters.
- **More performer photos:** up to 30 for a performer not on ThePornDB, several picked or dropped at once, and **Add
  from link**: the server fetches the picture — public internet addresses only (never your own network or the server;
  checked again after each redirect, at most 3), usual ports, pictures only, 30 MB and 20 seconds at most.
- **The wall** (Performers → **The wall**, or **On the wall** on a performer's page): who appears with whom as a 3D
  graph (2D too); click a performer to put them in the middle with all their videos as thumbnails, optionally with the
  people they share them with. Only performers matched to ThePornDB / FansDB / StashDB or filled in by hand.
- **Shared scenes:** videos using the same footage are found by comparing the frames of their seekbar previews
  (black, white and flat frames, the first and last seconds, and intros found in many videos are left out) and listed
  under the video (**Shares scenes with**, with times to jump to). They also rank higher among related videos. Runs
  after new seekbar previews and from **Management → Maintenance → Shared scenes**.
- **Re-encode: check the file first** (Server Settings → Re-encode, on by default): every packet is read and a few
  seconds at 10/50/90 % are decoded before re-encoding; a damaged file is marked failed with what was found instead of
  being re-encoded, and you get a notification.
- **MediaInfo…** in a video's Technical Details: MediaInfo's full report of the file in a window (with **Every field**
  and **Copy**). The video's **pHash** is shown under General.
- **Network logging:** every request the app sends out (ThePornDB, FansDB/StashDB, PMVHaven, Gemini, VirusTotal,
  Filester, update checks, photos, extensions) and every request it receives is logged under the category *network* —
  failures, timeouts and errors as warnings, slow ones as info, the rest at Debug. Keys and tokens in addresses are left
  out; headers and bodies are never logged.
- **ThePornDB: how long to wait and how often to try again** (Server Settings → Performers → **Wait for ThePornDB**,
  60 s, and **Tries after no answer**, 2). Each try without an answer is logged.
- **My Settings → Video → Which related videos:** best matches, or a random pick among all related videos.

### Changed
- Management → Logs' **User actions** view leaves out the new network entries.

### Fixed
- **A performer linked by hand to a ThePornDB profile spelled differently** (e.g. "Vana Rose" in your videos →
  ThePornDB's "Vanna Rose"): with merge aliases on, the videos show the profile's spelling, but that badge opened an
  empty page ("No videos with this performer"), the badge stayed grey, and a ♥ set before linking didn't show. The
  profile's own name now opens the profile (also from similar performers), and colour and ♥ follow it.
- Adding a photo to a performer who already had the most allowed could leave the new file and its row behind; the
  limit is now checked before anything is saved. A ThePornDB profile that received several photos when its name got
  linked no longer has all but one deleted by the next photo added — you're asked to remove them yourself first.
- Performer page: a missing space between "Not looked up on ThePornDB yet." and the next sentence.
- Filester messages pointed to "Admin → Credentials"; the credentials are under **Server Settings → Credentials**.

## [3.8.0] - 2026-11-25

### Added
- **Backups in more than one place.** Each Scheduler backup job has its own options (**Edit**): what goes in, how
  many of its backups to keep, up to 5 more folders each backup is copied to (an external drive, a NAS share), and
  an upload to a private Filester folder. So a failing or wiped disk doesn't take the backups with it.
  - **Copies** are read back and checked byte for byte before they get their name; a folder that can't be reached
    is reported and the other copies are still made. The copy folders' backups are listed on the Backups page,
    ready to test or restore. In a copy folder only the job's own backups are deleted when pruning.
  - **Filester** (API key under **Admin → Credentials → Filester**): a private folder “PMV Nexus backups” is made
    and used. What may leave the computer is enforced on saving the job and again before every upload: only
    encrypted backups (a backup password must be set), never the credentials (**Secrets**) or the videos, and in
    parts of at most 9 GB (Filester takes files up to 10 GB). Every upload's size is checked; a failed one
    leaves no parts behind. Only uploads this app made (recorded in `data/cloud_backups.json`) are ever deleted
    there, beyond the job's **Keep**.
  - **Create backup now** can upload too (**Also upload to Filester**, same rules).
  - Copies and the upload happen only after the backup passed its restore test. If one fails, the job's run is
    *failed* with the reason, and a notification says so; the backup and the other copies stay.
  - **Backups → Copies elsewhere** lists each job's copy folders and upload, the backups on Filester, and
    **Check Filester** (says whether it connected, and as whom).
- **Daily backup**, a new built-in Scheduler job: the database and settings every day at 02:30, keeping 7.
  **Weekly backup** on a new install also takes the thumbnails, previews and details files, video frames and seekbar
  previews, keeping 4.
- **Backup names say when, which version and what's in it:**
  `pmvnexus_backup_<date>_<time>_v<version>_<flags>.zip`, e.g. `pmvnexus_backup_20261125_183250_v3.8.0_a0b1c1d1e1f0.zip`.
  The date comes first, so names sort by date. The flags are a letter per part followed by 1 (in it) or 0: a
  credentials, b ThePornDB photos, c thumbnails/previews/details files, d video frames, e seekbar previews, f videos
  (the database and settings are always in). Older names keep working everywhere.
- **`backup_report.md` inside every backup:** for a person reading it — what started it (the Backups page and who,
  or which Scheduler job), when (local and UTC), the app version, a checklist of the parts with file counts and
  sizes, the split size, whether it's password-protected, where it was saved, where it gets copied/uploaded, and the
  steps with their times. In a password-protected backup it's encrypted like the rest.

### Changed
- **Password-protected backups show less without the password:** the part readable without it (`backup_info.json`)
  now holds only the format, the date and the job's id. The Backups page reads the rest with the saved password; a
  backup the saved password doesn't open is described from its name.
- **Each backup job keeps its own number of backups** (its **Keep**); backups made by hand on the Backups page, and
  older ones, still keep `backup.keep` (10). Backup jobs from before 3.8.0 get their options written in once —
  doing exactly what they did (Server Settings' "include thumbnails", keep 10) — so they show in the job dialog.
- The Scheduler's job type is now just **Backup**; the job card says what each backup job takes, keeps and copies.

### Fixed
- Scheduler job dialog: the cron field showed under the simple schedule too.
- Scheduler on a phone: a long job-type label made the page wider than the screen.

## [3.7.0] - 2026-11-25

### Added
- **Languages.** The whole interface — and the messages the server sends: errors, notifications, Tasks entries,
  job results — can be shown in other languages. Each person picks theirs in **My Settings → Language**; the
  admin chooses the default (also used on the sign-in page, which has its own small language list). Texts a
  language doesn't have yet show in English; video titles, names and tags stay as they are.
- **Getting languages:** admins install them from the app's GitHub repository (**Get languages from GitHub**,
  with **Update** when a newer file is published) or from a file. Every download is checked against GitHub's list
  of sizes and SHA-256 hashes, and every text is checked before it's used: a language file can only change words
  (no markup), and an entry that doesn't fit the English is ignored. Installed languages are kept in
  `data/languages` and go into backups.
- **Right-to-left languages** mirror the layout (sidebar on the right, text and buttons right to left); the player,
  its seekbar and frames, charts and the duration slider keep running left to right. Titles and names in another
  script keep their own direction, and sizes, times and names inside a sentence keep their own order ("13 MB").
- **For translators:** `languages/en.json` lists every text (generated from the code), with `TRANSLATING.md`
  (including a ready-made prompt for AI translation) and `python -m Tools.i18n missing / merge` to translate only
  what's new after an update. A **Translations** GitHub workflow checks every push: no English typed straight into
  a page, every language file valid, the list of hashes up to date. The release build runs the same check.
- **Player on touch screens:** **Loop** (left) and **Next video** (right, while a playlist plays) sit beside the big
  play/pause button in the middle, in the same round style, instead of in the control bar.
- **Backups, part by part:** besides the database and settings, a backup can hold the secrets, the ThePornDB
  performer photos, the thumbnails and previews, the video frames, the seekbar previews — and now **the videos
  themselves** (the whole library; asked a second time). The Backups page shows each one's files and size, the
  estimated size of the backup and the free space where backups go (updated every few seconds), and lists exactly
  what will go in before it starts. A backup that wouldn't fit isn't started (scheduled ones too), and one that runs
  out of space while being written stops and removes its unfinished file.
- **Split backups:** a backup bigger than a size you choose (1.9 to 50 GB) is written as numbered parts —
  `name.zip.001`, `.002`, … — one normal zip cut into pieces, which 7-Zip opens from the first part. The app lists,
  downloads (part by part), tests, restores and deletes the parts together; Setup restores one when you pick its
  `.001` file. Scheduled backups use it too.
- **Choose where a backup goes:** a backup made on the Backups page can be saved to any folder (e.g. a bigger or
  external drive) — the free space shown is that folder's. Folders used this way are remembered: their backups are
  listed (with their folder), tested, restored and deleted like the others, and skipped while the drive isn't there.
  Only the backups folder keeps just the newest ones.
- **Uninstall asks what else to delete**, one tick each with its size and folder: the library database and settings,
  the thumbnails/previews/frames, the backups, and the videos (backups and videos asked again). Each is deleted only
  in the folder shown for it, and only the files the app made.

### Changed
- **Performers aren't assumed to be women any more.** Every text about a performer is gender-neutral ("Find on
  ThePornDB", "Which profile is it?", "Someone else — split off", "Videos in the library"…), and someone whose
  gender isn't known (or is neither female nor male) gets a neutral placeholder picture instead of the female one.
- **Python 3.12 to 3.14.** `requirements.txt` now pins the exact package versions the app is tested with (it used
  to give minimum versions), and those need Python 3.12 or newer, so 3.11 is no longer supported. Setup, install.bat
  and install.sh look for 3.14, 3.13 or 3.12; an app folder whose `.venv` was made with 3.11 gets a new one on the
  next update (Setup installs Python 3.12 when the PC has none of them). **Management → Tools** flags a package
  whose version differs from the pinned one.
- **Task Manager shows PMV Nexus**, not pythonw.exe: Setup puts a copy of `PMVNexus.exe` in the app's Python
  environment, and that copy runs Python inside itself (the app, the tray icon and what they start). A Windows
  service still runs as python.exe.
- **Backups run in the background** (followed on Tasks, with a notification at the end), and Tasks shows both the
  whole job and the step it's on, each with its own bar. Pictures and videos are stored in the zip as they are
  instead of being compressed again (faster, same size). The restore test checks a backup's videos by their size
  instead of reading them all back; a restore skips videos that are already in place. Restoring a password-protected
  backup that the saved password opens no longer writes a decrypted copy of it first.
- Dates and numbers follow the chosen language. Scheduler results read as words in that language, without
  timestamps and addresses. The built-in jobs' names are translated while they keep their original name.
- The interface's styles use start / end instead of left / right throughout (no change in English).
- **A failed Windows install leaves its details in `C:\Logs`** (made when it isn't there):
  `PMVNexus-install-<date>-<time>.log` with what failed, the install log and Setup's own log. Its message says where.
- **Windows Setup: Cancel at every step, and it undoes what Setup did.** Cancel used to be gone once the files were
  copied (while the Python environment and packages, FFmpeg and the settings were set up). Now there's a Cancel
  button for those steps and on the pages after installing too. It asks first, listing what it will undo, stops the
  running step, then undoes this run: a new install is removed again (app folder, shortcuts, Apps entry, folders the
  set-up pages created, service, firewall rule, the Python Setup installed); an update puts the previous version
  back — its code (copied before the update), its Python environment (a changed one is made new, the old one kept
  aside until the update is done) and FFmpeg — and starts the app or service again. Only what this run created is
  deleted. Setup ending with an error is undone the same way. When installing the packages fails, Setup asks whether
  to undo the install or keep it to continue later.
- **Antivirus hints (the app isn't code-signed):** when a failed install looks like an antivirus's doing (a program
  of ours removed, a step that couldn't start, "access is denied" and the like), Setup says so and what to do: check
  the quarantine, allow the PMV Nexus folder, run Setup again. After installing, Setup checks that `PMVNexus.exe` is
  still there — without it the shortcuts don't work, so it says so; without its copy in `.venv` the app runs as
  pythonw.exe, and it says that too. The launcher's own error messages mention it as well. README and the guide
  explain the SmartScreen warning and how to check a download against its `.sha256` file.

### Fixed
- **Uninstall deleted backups outside the backups folder (data loss, earlier 3.7.0 builds only).** With **Backups**
  ticked it also deleted the backups in every other folder backups had been saved to (Backups → Save to), while the
  window showed only the backups folder. The library tick could also take backup files left in the `data` folder
  and every file in a logs or sign-ins folder chosen outside it. Now each tick deletes only in the folder it shows;
  backups in other folders are never deleted (listed as kept); backup files are only ever deleted by the Backups
  tick and video files only by the Videos tick; a logs folder you chose loses only the app's log files, a sign-ins
  folder you chose is kept; and deleting backups is confirmed once more, with the folder named.
- **Windows Setup, "Start with an empty library" on a new PC:** it could stop at once with "The app's settings can't
  be read" and no reason. Each of Setup's steps waited for a file saying it was done, and the previous step's file
  could still be there (an antivirus still reading it), so Setup went on before the step had even run. Every step now
  has its own file. Setup's helper also always says what went wrong (e.g. a package that isn't installed), and when it
  can't, the message gives its exit code and the last line of its log.

## [3.6.0] - 2026-11-20

### Added
- **Creators**, separate from the uploader: PMVHaven's "creator" list (who made the video, sometimes several people)
  is now read, next to the account that uploaded it. A video is listed under its creators and its uploader alike
  (filter, `creator:` search, sort, "More from…", related videos), and the video page shows "uploaded by …" when
  that's someone else. Videos already in the library get their creators from the details saved when they were
  downloaded (also for videos gone from the site), once, in the background; Sync with PMVHaven keeps them current.
- **Edit details → Creators**: add or change who made a video (suggestions from existing creators and uploaders);
  kept through syncs like tags. With none, the uploader counts as the creator.
- **Notifications menu**: clicking a notification opens a small menu instead of jumping straight away — open the
  video or page it's about, open Tasks (for downloads, re-encodes, repairs, uploads and jobs), see the log from
  around that moment (warnings and errors for a problem), or copy it.
- **Performers page: favourites** — a **♥ Favourites** button shows only your favourite performers, and the new
  **Favourites** sort puts them first (or last, with the order button), then by most videos. Favourites have a ♥
  before their name.
- **Re-encode queue: First and Last** on Tasks, as downloads have — First puts a video next, right after the one
  encoding now.

### Changed
- A finished or failed job about one video (e.g. finding songs) now links that video; Tasks is in its menu.
- **Library: ✕ next to the search box also clears the search text** (it cleared only the filters). The sort stays.

### Fixed
- **Tasks → Waiting wasn't in queue order for re-encodes** (e.g. after picking several videos to re-encode): only
  downloads were sorted. Everything waiting is now listed in the order it will run — downloads, then re-encodes,
  then repairs, each by its #.

## [3.5.0] - 2026-11-17

### Added
- **Performer badges coloured by gender**: female pink, male blue, trans / non-binary / intersex light purple, not
  known grey (from the ThePornDB profile, or set by hand on the performer's page — now also "Trans"). Each colour
  is in My Settings → Appearance; the tooltip says the gender.
- **Favourite performers**: ♥ on a performer's page (yours only, all her names count); her badges get a ♥.
  New library sort **Favourite performers**: their videos first, or last with the order button.
- **Saved searches** (🔖 next to Filters): save the whole view (search, filters, exclude, sort) under a name and open
  it again later; saved with your account.
- **Exclude** (Filters): leave out videos by word, or by field — `tag:avc title:downbad music:remix`.
- **Filters: Only without music / Only without performers.**
- **Tasks: the video a task is about is a link** to its page, e.g. "Finding songs: “After Party”", and the video
  being worked on in jobs that go through many (seekbar previews, video frames, Find songs for many, Make audio
  playable, Make previews H.264, converting while watching), also after the task finished.
- **Duration filter as a slider** with two handles snapping to 0–10, 12, 15, 20, 25, 30, 45, 60 minutes and no limit,
  plus exact m:ss boxes (seconds now count; older links in minutes still work).

### Changed
- **Clear filters** is now the ✕ next to the search box (it was at the bottom of the Filters panel).
- **Tags are yellow** by default (blue is now male performers'); a custom tag colour you chose is kept.
- **Logs: Copy** an entry (as JSON) or only its error details, and the traceback is shown readably under the
  JSON. Clicking or selecting text inside an open entry no longer closes it. Copy buttons also work when the app
  is opened over plain http on the home network.
- **Release notes** cover every version since the previous release (a version that wasn't released on its own is
  included instead of left out).
- **Release workflow:** renames the Discord server's version channel to the new version when a release is
  published (optional; see README → Making a release).
- **README** brought up to date with everything the app does (proxy, phones, converting while watching, Search this
  frame, ThePornDB performers, songs, multi-user, Scheduler, …).
- **Discord community:** link in the README (badge), on GitHub's "New issue" page and in the support section.

### Fixed
- **"Response content longer than Content-Length" errors in the log** when a browser asked for part of a video or
  preview beyond its end (e.g. the file got smaller after a preview conversion or a re-encode while a tab still had
  its old size). Such a request now gets the proper "range not satisfiable" answer, and a full download never sends
  more than the size it announced.

## [3.4.2] - 2026-11-16

### Fixed
- **Video frames: "Redo Frames" brought back the same placeholder pictures** for videos PMVHaven has no real
  timeline frames for. Redo Frames now makes them from the video file. Site frames that are all one placeholder
  picture are no longer used (the app makes them from the file), and videos that already have such frames get
  theirs made from the file once, in the background, after updating.

## [3.4.1] - 2026-11-16

### Added
- **Library: sort Random.** The order button becomes "Shuffle again": a new order each click. The order is kept
  in the address (next page, Back and reload keep it). Can also be your default sort (a new order each visit).

## [3.4.0] - 2026-11-15

### Added
- **Your own tab order in Management and Server Settings**: drag a tab, or the ⠿ button → up / down (phones,
  keyboard) → "Back to the usual order". Saved with your account; the first tab opens when you come to the page.
- **"See the log" on Tasks**: a finished task that failed or says "see the log" links to Management → Logs showing
  only the time it ran (the error and what led to it). The Logs page (and its export) can be limited to a time window.
- **Re-encode to the same codec to downscale** a video larger than 1080p (e.g. 8K HEVC → 1080p HEVC), from the
  Re-encode window with "Downscale to 1080p if larger" on.

### Changed
- **Find songs shows each song as soon as it's heard** (it can be added while the scan goes on), and its "song(s) so
  far" count keeps up, through Gemini's clips too.
- **Video frames under the player, vertical videos**: 24 frames made from the file instead of 8 (the site has only
  8), so they fill the row at about the height of a horizontal video's 8 instead of being about three times taller;
  every third shows its time. Vertical videos that already have frames get the 24 once, in the background, after
  updating. If they can't be made, the usual 8 are kept, shown as before.
- Server Settings' link to your own settings says **My Settings**.

### Fixed
- **Seekbar previews / video frames failed with "Couldn't read the video's length"** for files whose name or title
  has characters like "＊（）" on some Windows setups: FFmpeg's answers were read in Windows' code page instead of
  UTF-8. All FFmpeg/ffprobe output is now read as UTF-8, a probe that finds nothing says
  why in the log, and an MKV/WebM track's DURATION tag is used when the file gives no length.
- **Stats → Most watched**: a long title wraps in its column instead of pushing the time and plays onto a line of
  their own.

## [3.3.1] - 2026-11-15

### Added
- **Re-encode to AVC (H.264)**, next to HEVC and AV1 — for an HEVC/AV1 video an older device can't play. Its own
  quality and preset in Server Settings → Re-encode (default CRF 20, medium: the source was already compressed, so
  a low CRF keeps the extra loss invisible; files get bigger). Every codec can now go to every other one, except the
  one the video is already in.

## [3.3.0] - 2026-11-15

### Changed
- **Tags and performers are sorted A→Z** on the video page, in Edit details (sorted again as soon as you add or edit
  one) and everywhere else; numbers sort in order ("Part 2" before "Part 10").
- **Every word of a tag or performer name is capitalized** ("Alpha vs beta" shows as "Alpha Vs Beta"; "PMV" stays
  "PMV"). Music keeps its own writing.
- **Hover previews are always 8-bit H.264**: AV1, VP9 and 10-bit previews are converted when they first play, right
  after a download, and by the new Scheduler job "Make previews H.264" (added once, for the first night after
  updating). A graphics card's H.264 encoder (NVENC, Quick Sync, AMF, VideoToolbox) is used when it works and a short
  test encode shows it's faster than x264. The videos themselves are not changed.

### Fixed
- **Names → Rename / merge couldn't change only the capitals** ("PMV" shown as "Pmv" → "PMV"): the new writing wasn't
  seen as a change. It now rewrites every way the name is written in every video and becomes the spelling shown.

## [3.2.1] - 2026-11-14

### Changed
- **Search frame: Yandex is built in by default**, next to Google Lens (for anyone who hasn't changed the sites;
  otherwise My Settings → Video page → Add Yandex, or "Back to Google Lens + Yandex").

### Fixed
- **Confirmations asked from the notifications panel couldn't be answered** ("Delete all notifications?"): the panel
  lay over them, so any click there — even on Delete or Cancel — closed the panel instead. Confirmations now sit above
  every panel; Esc answers the confirmation first.
- **Search frame on Yandex didn't work** ("Yandex didn't answer as expected"): the app's server now uploads the frame
  the way Yandex's own page does ("post, redirect, get") and the tab opens the results Yandex sends back. Any Yandex
  entry you added switches over by itself (Yandex refuses the upload straight from a browser). When it fails, the log
  says what Yandex answered.
- **"Cancel 1 running task(s), timeout graceful shutdown exceeded"** in the log when the app stops didn't say what was
  cancelled: it's now a warning naming the requests that were still open (nearly always a video still playing in a
  browser tab — nothing of the app's own work is lost), and the traceback that followed it is gone.

## [3.2.0] - 2026-11-14

### Added
- **Search frame** (⚙ in the player): pauses the video and looks up the picture on screen on a reverse image search
  site in a new tab — Google Lens by default, Yandex built in too, more sites in My Settings → Video page → Search
  this frame. The picture goes from your browser to that site (through the app's small /frame-search page, the only
  page allowed to send a form to another site); only for Yandex, whose upload answers with the address of its results,
  the app's server passes it on.
- **Video frames under the player** (like PMVHaven's video timeline; **off by default** — the seek bar's previews do
  the same; switch them on in My Settings → Video page): a row of pictures from across the video with their time —
  click one to jump there; the one you're in is highlighted. PMVHaven's own timeline frames when the video has them,
  otherwise 8 made from the file (uploads, videos gone from the site), evenly spread. Small WebP files (at most
  320 px) in the cache folder's `.frames`; new videos get them by themselves, others when their page is opened, or all
  at once from Management → Maintenance → Video frames. **Redo Frames** (with the video's buttons) makes them again.
- **Notifications for possible duplicates:** when a duplicate scan (after downloads, re-encodes or repairs, the daily
  one or Scan now) finds a pair it hadn't found before: "Possible duplicate: “New video” — looks like “Older video”
  (94% match)", opening Management → Duplicates. More than 5 new pairs at once give one summary instead. Pairs you
  marked "not duplicates" stay quiet, and pairs found before 3.2.0 aren't announced. For admins; pop-ups can be
  switched off in My Settings → Notifications → "Possible duplicates found".
- **Audio browsers can't play is converted to AAC** (PCM, AC-3, DTS, TrueHD, ALAC, MP2 played silent in some or all
  browsers): right after a download, and for the videos already in the library by the new Scheduler job **Make audio
  playable** — added once, for the first night after updating (02:00), or start it with Run now. The picture isn't
  touched.
- **One-time Scheduler jobs:** a job can run once at a date and time, then switches itself off.
- **Starting volume** (My Settings → Video page): the volume videos start at (default 10 %), or keep the volume you
  last set in each browser (on by default, as before).
- **♥ badge on videos in your Favorites** (like the 💀 one for videos gone from the site): on thumbnails (also the
  small ones) and in the table; it updates as soon as you add or remove a favorite. Can be turned off in
  My Settings → Library → badges ("♥ In my Favorites").
- **Screenshots** in the README and the Guide (also shown in Help → Guide, which can now show pictures) — a demo
  library with invented titles, names and numbers and abstract generated videos. Examples in the app (My Settings,
  Server Settings, search help) use invented names too.

### Changed
- **Video page:** the title and **🎲 Random** (was "Discover again") are above the player, in the video's own column —
  the related videos start at the top on the right, and go below everything else in a narrow window; the uploader
  and details come right under the player. The Library / Back link is gone: **Library** in the sidebar takes
  you back to the library as you left it (filters, page) from any page, so the "Back button" setting is gone too.
  The description has a **Description** heading; **Technical Details** are split into General / Video / Audio / Other,
  side by side when there's room; the videos in **Related videos** and **More from …** have the ⋮ menu;
  **Repair/Update** is spelled that way.
- **"My Settings" and "Server Settings"** are written that way everywhere.
- **Volume slider:** 2.5× taller, in 1 % steps (dragging, mouse wheel, arrow keys — was 5 %, so anything below
  about 3 % jumped to 0), with the value shown above it.
- **Sort:** "Duration" is "Duration (length)".
- **ThePornDB performer photos have their own folder**, `data/performers`, instead of the cache folder (which has a
  folder per creator). The app moves them by itself on the first start.
- **Your place in a video is saved every 5 s instead of 10** while it plays (also still on pause, seek, end and
  closing the tab).
- **Windows shows "PMV Nexus" instead of "pythonw"**: the Start-menu, desktop and start-with-Windows shortcuts now
  open a small `PMVNexus.exe` (with the app's icon and name), so Task Manager's Startup tab, Explorer and the Start
  menu show PMV Nexus. It just starts the app's Python and exits — the running app itself is still Python. Run the
  new Setup over your install; it replaces the shortcuts.

### Fixed
- **"Interrupted: Duplicate scan (after download) — CancelledError"** in the notifications: a download finishing
  while the scan for the one before was running cancelled that scan. It now finishes, and one more scan follows
  for the videos that came in meanwhile.
- **The page background stopped after one screen** on long pages (Help, settings...) in some browsers: it now
  reaches the bottom of every page.
- **Performer photos were missing after restoring a backup with other folders** (the database still had the old
  computer's paths, e.g. `G:\…\cache\performers\…`, and the log showed "File … does not exist"): photos — ThePornDB's
  and those added by hand — are now looked for in today's folders at every start and found again. A missing photo is
  simply not shown, no longer an error in the log.
- **The video page didn't update after Repair/Update** (views, likes, description... stayed as they were until you
  reloaded the page): it now reads the new details as soon as the video changes.
- **A black window flashed for a moment when hovering a video** (the first time per video, on Windows when the app
  runs without its console — tray, shortcuts, service): FFprobe, checking the hover preview, opened a console
  window. No program the app starts (FFprobe, FFmpeg, virus scanners...) opens a window any more.

## [3.0.0] - 2026-11-13

**The first public release — open beta.** Versions before it were private development builds; their history isn't
listed here. Bug reports and ideas are welcome: [Issues](https://github.com/edstagdh/PMV_Nexus/issues). Security
problems: see [SECURITY.md](SECURITY.md).

### What PMV Nexus does
- **Adds videos by link** from PMVHaven, PornTubeAI and HMVHaven, using only the sites' official API with your
  own API key: the video's details, and the file from the site's own download endpoint (only videos the site
  offers for download). It never reads the sites' web pages or signs in to them.
- **Library:** grid / list / table views, search with prefixes and wildcards, filters (tags, performers, codec,
  quality, orientation, duration, rating), bulk editing and bulk actions, rename, repair / update, duplicate
  detection (grayscale and perceptual-hash comparison, with audio checks), performer profiles (ThePornDB),
  uploads of your own files.
- **Songs in videos:** Shazam (free), optionally Google Gemini AI (free-tier API key) — Shazam only, Gemini on
  Shazam's misses, both as a second opinion, or Gemini only; chosen in the settings and per run. Finds are
  suggestions you add or dismiss; the AI's are marked.
- **Watching:** a built-in player with 720p conversion while you watch, seekbar previews, A-B repeat, a
  mini-player, playlists (manual and smart), continue watching, Currently Playing, Discover.
- **Re-encoding** to HEVC or AV1 with a queue, CPU limits and progress.
- **Users and roles** with fine-grained permissions, notifications, a Tasks page, a Scheduler, statistics and an
  action log (which also names the credentials that were changed — never their values).
- **Backups** (optionally password-protected), restore into newer versions and onto another computer (folders
  checked and moved), a weekly backup job.
- **Installs:**
  - **Windows Setup:** a new library or one from a backup, folders, admin account, browser and port; runs as an
    app with a tray icon or as a Windows service; uses Python 3.11–3.14 when installed (newest first), otherwise
    installs Python 3.12.
  - **Updates:** run the newer Setup — it closes a running app (and starts it again), replaces the app's code
    folders as a whole, remakes a `.venv` made with an unsupported Python, and offers "See what's new".
  - **Uninstalling** closes a running app first and leaves nothing of the app behind; your library and settings
    only go if you say so.
  - `install.sh` for Linux / macOS (optional systemd user service) and `install.bat`.
- **Extensions:** optional add-ons in an `extensions/` folder (actions, settings panels, credentials,
  permissions, sources), with nothing shown when there are none.
- A companion **userscript** (`userscript/pmv-nexus.user.js`) that adds videos from the site and marks the ones
  you already have; it updates itself from this repository.

### Upgrading from a private 2.x build
- Run the 3.0.0 Setup over it (or replace the files and run `install.bat` / `install.sh`); the library, users and
  settings are kept, and the database is upgraded on the first start.
- **Removed:** the site sign-in (Server settings → Connections) and site account credentials, reading the sites'
  web pages (`download.website_fallback`), Share (now a private extension), and AudD. Their stored credentials stay
  in `data/secrets.db`, unused; old `config.yaml` keys for them are ignored. `songs.gemini: true` becomes the method
  "Shazam, then Gemini".
- No longer installed: Playwright and its Firefox, `beautifulsoup4`, `lxml`, `kurigram`. Setup removes the old
  `runtime\ms-playwright` folder; elsewhere it can be deleted by hand.
- **Terms of use:** personal use only — accounts are for you and the people you live with, not for a public or
  commercial service; if you let others use your install you're responsible for their use too.
