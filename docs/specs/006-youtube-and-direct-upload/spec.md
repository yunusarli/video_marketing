# Spec 006: YouTube Shorts and direct file upload

- **Status:** done
- **Plan:** `plan.md` sections 2, 4.2 and 6.4
- **Decisions:** ADR-0008, ADR-0016

## Goal

A profile whose upload-post profile has a YouTube account posts there like it posts to TikTok and Instagram. Publishing also works from a machine that has no public address, because a video on the local disk is uploaded as a file.

## Non-goals

- Scraping YouTube for research. Research stays on TikTok and Instagram.
- YouTube-specific options such as playlists, thumbnails and privacy. Posts are public, as on the other platforms.
- A control in the dashboard for choosing a profile's platforms. They follow the connected accounts when the profile is added; the API accepts changes.

## Behavior

When a profile is added, its platforms are the connected accounts among TikTok, Instagram and YouTube. Every video of the profile is posted to those platforms in one upload. A YouTube post takes its title from the first line of the caption. The dashboard shows YouTube posts with their status, link and numbers next to the others.

A video in local storage is sent to upload-post as a file. A video in a bucket is sent as a signed link.

## Acceptance criteria

- [x] A profile added for an upload-post profile with only YouTube connected gets `["youtube"]` as its platforms.
- [x] A profile's platforms can be changed to any of the three; unknown names are dropped.
- [x] Publishing a video of a YouTube profile sends one upload for `youtube` and stores one post for it.
- [x] An upload that includes YouTube carries a title of at most 100 characters taken from the caption's first line, without hashtags.
- [x] An upload without YouTube carries no YouTube title.
- [x] A video in local storage is uploaded as a file, with no link.
- [x] A video in a bucket is handed over as a signed link, with no file.
- [x] An upload with neither a link nor a file is refused before anything is sent.

## Edge cases

- The file is missing from local storage: the link is used, as before.
- A caption that starts with hashtags only: the title falls back to "Video".

## Open questions

None.
