#!/usr/bin/env node
/**
 * Renders a template folder to an MP4, or a single frame to a PNG.
 *
 *   node render.mjs --entry <template folder or index.tsx> --props <props.json>
 *                   --out <video.mp4> [--public <folder with audio and images>]
 *   node render.mjs --entry ... --props ... --still <frame.png> [--frame 45]
 *
 * The template may live anywhere on disk. `remotion`, `react` and `@vmp/video-kit` are
 * resolved from this package. Prints one JSON line with the result on stdout.
 */
import { bundle } from "@remotion/bundler";
import { ensureBrowser, renderMedia, renderStill, selectComposition } from "@remotion/renderer";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const nodeModules = path.join(here, "node_modules");

function parseArgs(argv) {
  const args = {};
  for (let i = 0; i < argv.length; i += 1) {
    const key = argv[i];
    if (!key.startsWith("--")) continue;
    const next = argv[i + 1];
    if (next === undefined || next.startsWith("--")) {
      args[key.slice(2)] = true;
    } else {
      args[key.slice(2)] = next;
      i += 1;
    }
  }
  return args;
}

function fail(message) {
  process.stdout.write(`${JSON.stringify({ ok: false, error: message })}\n`);
  process.exit(1);
}

const args = parseArgs(process.argv.slice(2));
if (!args.entry || !args.props || (!args.out && !args.still)) {
  fail("usage: render.mjs --entry <folder> --props <json> (--out <mp4> | --still <png>)");
}

let entry = path.resolve(String(args.entry));
if (fs.existsSync(entry) && fs.statSync(entry).isDirectory()) {
  entry = path.join(entry, "index.tsx");
}
if (!fs.existsSync(entry)) fail(`template entry not found: ${entry}`);

let inputProps;
try {
  inputProps = JSON.parse(fs.readFileSync(path.resolve(String(args.props)), "utf8"));
} catch (error) {
  fail(`could not read props: ${error.message}`);
}

const publicDir = args.public ? path.resolve(String(args.public)) : undefined;

try {
  await ensureBrowser();

  const serveUrl = await bundle({
    entryPoint: entry,
    rootDir: here,
    publicDir,
    enableCaching: false,
    // The template registers its root through the kit, not in the entry file itself.
    ignoreRegisterRootWarning: true,
    webpackOverride: (config) => ({
      ...config,
      resolve: {
        ...config.resolve,
        // The template is outside this package: find its imports here.
        modules: [nodeModules, "node_modules"],
        alias: {
          ...(config.resolve?.alias ?? {}),
          "@vmp/video-kit": path.join(here, "src", "kit", "index.ts"),
          // One copy of each, or React hooks break.
          react: path.join(nodeModules, "react"),
          "react-dom": path.join(nodeModules, "react-dom"),
          remotion: path.join(nodeModules, "remotion"),
        },
      },
    }),
  });

  const composition = await selectComposition({ serveUrl, id: "Video", inputProps });
  const info = {
    width: composition.width,
    height: composition.height,
    fps: composition.fps,
    durationInFrames: composition.durationInFrames,
  };

  if (args.still) {
    const output = path.resolve(String(args.still));
    fs.mkdirSync(path.dirname(output), { recursive: true });
    const frame = Math.min(Number(args.frame ?? 0) || 0, composition.durationInFrames - 1);
    await renderStill({ composition, serveUrl, output, frame, inputProps });
    process.stdout.write(`${JSON.stringify({ ok: true, still: output, frame, ...info })}\n`);
  } else {
    const output = path.resolve(String(args.out));
    fs.mkdirSync(path.dirname(output), { recursive: true });
    await renderMedia({
      composition,
      serveUrl,
      codec: "h264",
      outputLocation: output,
      inputProps,
      concurrency: args.concurrency ? Number(args.concurrency) : null,
    });
    process.stdout.write(`${JSON.stringify({ ok: true, out: output, ...info })}\n`);
  }
  fs.rmSync(serveUrl, { recursive: true, force: true });
  process.exit(0);
} catch (error) {
  fail(error?.stack ?? String(error));
}
