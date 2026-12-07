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

**First release:** a web portal and a Chromium kiosk player on a Windows PC connected to a display. One account owner can upload files from a computer or import them from Google Drive; search, preview, download, replace, duplicate and soft-delete files; create folders; build ordered playlists with per-item duration; create one-time and recurring schedule events; pair a player by short-lived code; and assign a file, playlist or schedule to a screen. Images (JPEG/PNG), H.264 MP4, PDF, DOCX and PPTX are supported. Documents are converted to display pages before they can be assigned. The player caches a published manifest and media so a temporary network outage does not interrupt content already downloaded.

**Not in this release:** template/apps/feeds content, camera import, Dropbox/OneDrive import, nested playlists, tagging, screen groups, team permissions, advanced transitions, audio mixing, temporary takeover, native TV/mobile players and billing. The asset model records source provenance, but each additional import provider needs its own authentication, error and permission testing. Google Drive is the first external source because it proves that path without making three integrations a release dependency. Limits are enforced by account configuration rather than hard-coded from the trial UI.

**Success check:** on a Windows test player, an owner can upload an image, pair the screen, assign it and see it play. The same player can loop a playlist and switch to a schedule event at the right local time. Replacing a referenced file updates playback without a broken frame. With the network disconnected after prefetch, the last published content continues to play.

## System design and decisions

| Area | Plan and reason |
| --- | --- |
| Portal and API | React/TypeScript portal and one NestJS API. A modular monolith keeps asset, playlist, schedule and screen rules in one deployable system while the slice is small. Managed authentication supplies sign-in; the first release has one owner role per account. |
| Data and media | PostgreSQL stores accounts, folders, assets, immutable asset versions, playlist items, events, screens and assignments. Private object storage holds originals and derived media; the player receives short-lived download URLs. Uploads go directly to storage through signed URLs so large files do not pass through the API. |
| Processing | A background worker validates MIME type and size, scans uploads, creates thumbnails, transcodes unsupported video variants to H.264 MP4, and renders document pages. Google Drive import uses a read-only OAuth grant to copy selected files into the same pipeline. An asset becomes assignable only when its current version is ready. Failed jobs remain visible with a retry or replacement path. |
| Pairing | The player requests a random, short-lived, single-use pairing code. The API claims it in one transaction, binds a device identity to an account and rate-limits guesses. Only an authenticated owner can pair or unpair. The screen records its time zone and heartbeat. |
| Publishing | An assignment points to an asset, playlist or schedule. The API resolves it to a versioned manifest with concrete media versions, durations and schedule rules. The player polls for a newer manifest every 30 seconds, downloads new media, then switches atomically. This avoids a live socket service in the first release and gives a bounded online update delay. |
| Schedule semantics | Events store local clock time plus recurrence. Each screen evaluates the same schedule in its configured IANA time zone. On a skipped daylight-saving hour, the event starts at the next valid local time; on a repeated hour, it starts at the first occurrence. The editor warns on overlaps; if the user keeps one, the latest updated event wins, matching current SCIO behavior. A configured default asset or playlist fills gaps; otherwise the screen is intentionally blank. Tests cover daylight-saving changes and midnight boundaries. |
| File lifecycle | Replacing a file creates a new version under the same asset ID, so playlist and schedule references remain valid. A new manifest is published only after processing succeeds. Deletion moves the asset to Trash; if it is actively referenced, the UI shows the usages and requires reassignment before removal. |

The core relationships are: `Account → Folder → Asset → AssetVersion`; `Playlist → ordered PlaylistItem → Asset`; `Schedule → Event → Asset or Playlist`; `Screen → Assignment → Asset, Playlist or Schedule`. Every query and storage key is scoped to the account. The API enforces file-size, storage and screen-count limits before accepting an upload or pair request.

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

Assume **three full-time engineers** (two web/backend, one player), **half-time QA** and a product/design reviewer for five days. An engineer-day is eight hours. The estimate is **90 engineer-days** of implementation plus **18 engineer-days (20%) contingency** for format and device surprises. Three engineers provide 120 engineer-days over eight weeks; the remaining 12 days absorb reviews, integration and release coordination. QA needs about 20 days across the eight weeks. This is a delivery estimate for a team, separate from the roughly ten hours spent writing this plan.

| Order | Work and exit check | Engineer-days | Target |
| --- | --- | ---: | --- |
| 1 | Account shell, database, storage, deployment and Windows player spike. A test player can request a code and report a heartbeat. | 8 | Week 1 |
| 2 | Thin vertical path: upload one JPEG, pair one player, assign the file and display it. This exposes device and publishing risks before building the full editors. | 14 | Week 2 |
| 3 | Asset library and folders; direct upload, Google Drive import, validation, previews, replace/duplicate/download/delete, video and document processing. Confirm plan limits and failed-upload recovery. | 18 | Weeks 3–4 |
| 4 | Playlist editor: ordered files, duration, preview and auto-save. Confirm two files loop in the chosen order and edits reach an assigned player. | 12 | Weeks 4–5 |
| 5 | Schedule calendar: one-time/recurring events, overlap warning, default content, screen-local time. Confirm a playlist-to-asset transition and a gap on two test time zones. | 14 | Weeks 5–6 |
| 6 | Player prefetch, atomic manifest switch, offline cache, reconnect and document/video playback. Confirm replacement never leaves a blank frame. | 12 | Weeks 3–7, parallel |
| 7 | End-to-end tests, monitoring, accessibility pass, load checks, pilot on five Windows players at two locations, rollback/runbook. | 12 | Weeks 7–8 |
| | **Base total** | **90** | **Eight calendar weeks with contingency** |

The dependencies are deliberate: the image-to-screen path precedes the asset library; playlists depend on ready assets; schedules depend on playlists and the player's time model. Player resilience proceeds alongside the portal work. I would review the plan after the Week 2 vertical slice and spend contingency on proven risks rather than extending the feature list.

## Verification and rollout

Automated checks cover upload validation and account limits; playlist order and duration; recurring events, overlaps, daylight-saving boundaries and default gaps; pairing-code expiry/reuse; manifest versioning; and replacement while content is referenced. Integration tests exercise upload → processing → playlist → schedule → assignment. A Windows player test runs with a real display, videos and rendered documents, then loses and regains network access. Browser preview alone is not proof of device playback.

The pilot starts with one internal screen, then five screens across two locations. We monitor processing failures, stale heartbeats, manifest download errors, blank-screen time, and the delay from assignment to display. Release gates: no cross-account access; no invalid or unprocessed media published; online updates visible within 60 seconds in the pilot; cached content continues for a 24-hour network outage; and a rollback can restore the previous manifest. If document conversion or Google Drive OAuth takes longer than expected, keep the proven local-upload and image/video path in the pilot and publish the cut explicitly. Do not trade away pairing security, account isolation or reliable playback to preserve a date.
