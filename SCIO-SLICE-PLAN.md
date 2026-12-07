# SCIO Slice Plan — Brief A

**Chosen brief:** A — Assets, Playlists, Schedules and Screens  
**Trial account:** duongkhatoan25d@gmail.com  
**Planning date:** 7 December 2026

## Why this slice

The first useful outcome is a file playing on a paired screen. Brief A lets the team prove that outcome early, then add playlists and schedules without building a wider management platform first. I would deliver a narrow, reliable path from upload to playback on one player platform. The plan is for a new implementation, not a list of changes to OptiSigns' existing code.

## What I learned from SCIO

I used the trial portal on 7 December 2026. Files/Assets offers filters for images, videos and documents, folders, preview and file actions. Its upload dialog accepts local files and shows Camera, Google Drive, Dropbox and OneDrive as sources; the trial dialog displayed up to 50 files per upload and 1 GB per file. In Playlists, the sample playlist showed ordered items with individual durations, an asset panel and a “Push to Screens” action. I created a research schedule with a 30-minute event using that sample playlist. The event editor offers an asset or playlist, start/end, repetition and, for an asset, scale. The push dialog offered immediate, scheduled and temporary modes, but I did not push: the trial account has no paired screen. The Add Screen flow asks for the pairing code shown by the player and has a lowercase-code option. The schedule I created is named **SCIO Slice Plan Research**; it is not assigned to any device.

I checked those observations against the Help Center. In SCIO today, playlist changes save automatically; schedule gaps can play default content; overlapping events raise a warning, with the most recently updated event taking precedence if the overlap is kept; and schedule clock times are interpreted in each screen's local time. These details matter more to the design than copying every visible setting. Sources: [Files/Assets](https://support.optisigns.com/hc/en-us/articles/360016247974-How-to-Upload-Manage-Your-Files-Assets), [Playlists](https://support.optisigns.com/hc/en-us/articles/28295104605843-How-to-Create-Use-Playlists), [Schedules](https://support.optisigns.com/hc/en-us/articles/360016981853-Creating-and-Using-Schedules-with-OptiSigns), [Pairing](https://support.optisigns.com/hc/en-us/articles/360016374813-Set-Up-Add-or-Unpair-a-Screen). Actual playback and device reconnection remain to be validated on hardware.

## Delivery boundary

**First release:** a web portal and a Chromium kiosk player on a Windows PC connected to a display. One account owner can upload files from a computer or import them from Google Drive; search, preview, download, replace, duplicate and soft-delete files; and set a file thumbnail. The owner can build ordered, looping playlists with per-item duration and default scale; create one-time and recurring schedule events with default content between events; pair a player by short-lived code; set its name, orientation and time zone; and assign a file, playlist or schedule to it. Each of the four libraries (files, playlists, schedules and screens) has one-level folders with create, rename and move actions. Folders organize the portal; they do not target content to every screen inside them. Accepted media are JPEG/PNG images, H.264 MP4 videos and PDF documents. PDFs are rendered to display pages before assignment. The player caches a published manifest and media so a temporary network outage does not interrupt content already downloaded.

**Not in this release:** template/apps/feeds content, camera import, Dropbox/OneDrive import, DOCX/PPTX conversion, other video codecs, nested playlists, tagging, screen groups, team permissions, advanced transitions, audio mixing, temporary takeover, native TV/mobile players and billing. The asset model records source provenance, but each additional import provider needs its own authentication, error and permission testing. Google Drive is the first external source because it proves that path without making three integrations a release dependency. Limits are enforced by account configuration rather than hard-coded from the trial UI.

**Success check:** on a Windows test player, an owner can upload an image, pair the screen, assign it and see it play. The same player can loop a playlist and switch to a schedule event at the right local time. Replacing a referenced file updates playback without a broken frame. With the network disconnected after prefetch, the last published content continues to play.

## System design and decisions

| Area | Plan and reason |
| --- | --- |
| Portal and API | React/TypeScript portal and one NestJS API. A modular monolith keeps asset, playlist, schedule and screen rules in one deployable system while the slice is small. Managed authentication supplies sign-in; the first release has one owner role per account. |
| Data and media | PostgreSQL stores accounts, one-level folders typed by library, assets, immutable asset versions, playlist items, events, screens and assignments. Private object storage holds originals and derived media; the player receives short-lived download URLs. Uploads go directly to storage through signed URLs so large files do not pass through the API. |
| Processing | A background worker validates MIME type, codec and size, scans uploads, creates thumbnails and renders PDF pages. Unsupported video codecs and Office documents fail with a clear format message rather than entering the playable library. Google Drive import uses a read-only OAuth grant to copy selected files into the same pipeline. An asset becomes assignable only when its current version is ready. Failed jobs remain visible with a retry or replacement path. |
| Pairing | The player requests a random, short-lived, single-use pairing code. The API claims it in one transaction, binds a device identity to an account and rate-limits guesses. Only an authenticated owner can pair or unpair. The owner can set the screen name, orientation and time zone; the screen reports a heartbeat. |
| Publishing | An assignment points to an asset, playlist or schedule. The API resolves it to a versioned manifest with concrete media versions, durations and schedule rules. The player polls for a newer manifest every 30 seconds, downloads new media, then switches atomically. Polling bounds discovery, not cold-media download time. On reconnect, the player requests fresh signed media URLs even if its manifest version has not changed. This avoids a live socket service in the first release. |
| Schedule semantics | Events store local clock time plus recurrence. Each screen evaluates the same schedule in its configured IANA time zone. On a skipped daylight-saving hour, the event starts at the next valid local time; on a repeated hour, it starts at the first occurrence. The editor warns on overlaps; if the user keeps one, the latest updated event wins, matching current SCIO behavior. A configured default asset or playlist fills gaps; otherwise the screen is intentionally blank. Tests cover daylight-saving changes and midnight boundaries. |
| File lifecycle | Replacing a file creates a new version under the same asset ID, so playlist and schedule references remain valid. A new manifest is published only after processing succeeds. Deletion moves the asset to Trash; if it is actively referenced, the UI shows the usages and requires reassignment before removal. |

The core relationships are: `Account → Folder(kind) → Asset, Playlist, Schedule or Screen`; `Asset → AssetVersion`; `Playlist → ordered PlaylistItem → Asset`; `Schedule → Event → Asset or Playlist`; `Screen → Assignment → Asset, Playlist or Schedule`. Every query and storage key is scoped to the account. The API enforces file-size, storage and screen-count limits before accepting an upload or pair request.

```mermaid
flowchart LR
  Portal[Web portal] --> API[NestJS API]
  Portal -->|signed upload| Storage[Private object storage]
  API --> DB[(PostgreSQL)]
  API --> Worker[Media worker]
  Worker --> Storage
  Player[Windows kiosk player] -->|pair and poll manifest| API
  Player -->|download and cache media| Storage
```

## Build order and estimate

Assume **three full-time engineers** (two web/backend, one player), **half-time QA** and a product/design reviewer for five days. An engineer-day is eight hours. The estimate is **100 engineer-days** of implementation plus **20 engineer-days (20%) contingency** for import and device surprises. Three engineers provide 135 engineer-days over nine weeks; the remaining 15 days absorb reviews, integration and release coordination. QA needs about 22–23 days across the nine weeks. This is a team delivery estimate; the brief's roughly ten focused hours is the budget for writing this plan, not the build.

| Order | Work and exit check | Engineer-days | Target |
| --- | --- | ---: | --- |
| 1 | Account shell, database, storage, deployment and Windows player spike. A test player can request a code and report a heartbeat. | 8 | Week 1 |
| 2 | Thin vertical path: upload one JPEG, pair one player, name and assign the screen, and display the file. This exposes device and publishing risks before building the full editors. | 14 | Week 2 |
| 3 | Asset library: upload/validation/PDF and video processing (6 days), library actions/folders/thumbnail (9), Google Drive import (5), smoke tests (2). The player engineer owns five of these days, leaving 17 for web/backend. Confirm plan limits and failed-upload recovery. | 22 | Weeks 3–5 |
| 4 | Playlist editor: ordered files, duration (at least four seconds per item and four seconds per PDF page), default scale, folders, preview and auto-save. Confirm two files loop in the chosen order and edits reach an assigned player. | 12 | Weeks 4–5 |
| 5 | Schedule calendar: one-time/recurring events, overlap warning, gap default, folders and screen-local time. Confirm a playlist-to-asset transition and a gap on two test time zones. | 15 | Weeks 6–7 |
| 6 | Player prefetch, atomic manifest switch, offline cache, reconnect and PDF/video playback (11 days); screen orientation, time-zone controls and screen folders (4 web/backend days in Weeks 6–7). Confirm replacement never leaves a blank frame. | 15 | Weeks 3–7, parallel |
| 7 | End-to-end tests, monitoring, accessibility pass, load checks, pilot on five Windows players at two locations, rollback/runbook. | 14 | Weeks 8–9 |
| | **Base total** | **100** | **Nine calendar weeks with contingency** |

The dependencies are deliberate: the image-to-screen path precedes the asset library; playlists depend on ready assets; schedules depend on playlists and the player's time model. During Weeks 3–5, the two web/backend engineers have 30 days: 17 for the asset row and 12 for playlists, with one day for integration. The player engineer contributes five asset-processing days and develops player resilience in parallel. During Weeks 6–7, the web/backend engineers use 15 days for schedules and four for screen settings/folders, leaving one integration day. I would review the plan after the Week 2 vertical slice and spend contingency on proven risks rather than extending the feature list.

## Verification and rollout

Automated checks cover upload validation and account limits; folder create/rename/move and the chosen setting in each library; playlist order and duration; recurring events, overlaps, daylight-saving boundaries and default gaps; pairing-code expiry/reuse; manifest versioning; and replacement while content is referenced. Integration tests exercise upload → processing → playlist → schedule → assignment. A Windows player test runs with a real display, videos and rendered PDFs, then loses and regains network access. Browser preview alone is not proof of device playback.

The pilot starts with one internal screen, then five screens across two locations. We monitor processing failures, stale heartbeats, manifest download errors, blank-screen time, and the delay from assignment to display. Release gates: no cross-account access; no invalid or unprocessed media published; a healthy online player discovers a new manifest within 45 seconds; already-cached content switches within 60 seconds of assignment; cached content continues for a 24-hour network outage; and a rollback can restore the previous manifest. These timing checks use a 10 Mb/s link and a player with its media cache ready. Cold media is shown only after a verified download, with progress visible in the portal; it has no 60-second promise. A reconnect test expires a signed URL before download and verifies renewal. If PDF rendering or Google Drive OAuth takes longer than expected, keep the proven local-upload and image/video path in the pilot and publish the cut explicitly. Do not trade away pairing security, account isolation or reliable playback to preserve a date.
