# @vmp/video-templates

Remotion code shared by every video format.

- `src/kit/` is the video kit, imported by templates as `@vmp/video-kit`: prop types, timing helpers, and components (background, safe area, captions, hook title, phone screenshot, talking character, end card), motion helpers (`enter`, `leave`, `wordTime`, `Rise`, `Counter`, `TypedText`, `PushIn`) and sound (`Music`, `Sfx`). A template's own music and sound files live in its `audio/` folder and are imported by its code.
- `starter/` is the template every new format starts from. The video agent copies it into the format's workspace and rewrites it.
- `render.mjs` renders a template folder, wherever it is on disk, to an MP4 or a single PNG frame.

## Commands

- `pnpm test` runs the kit's unit tests.
- `pnpm typecheck` type-checks the kit and the starter.
- `node render.mjs --entry <template folder> --props <props.json> --public <asset folder> --out <video.mp4>`
- `node render.mjs --entry <template folder> --props <props.json> --public <asset folder> --still <frame.png> --frame 45`
- `pnpm studio` opens the starter in Remotion Studio.

## Gotchas

- The first render downloads Chrome Headless Shell (about 130 MB) into `node_modules/.remotion/`.
- A template receives everything through props and must not fetch data. Files are referenced with `staticFile(name)` and must be in the folder passed as `--public`.
- Output is always 1080×1920 at 30 fps. The length comes from `durationSeconds` in the props, plus 3 seconds when the call to action is an end card.
- On a Linux server, Chrome needs the system packages listed in `docs/integrations.md`.
