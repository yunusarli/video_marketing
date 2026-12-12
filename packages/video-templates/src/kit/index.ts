/**
 * The video kit: what a template imports as `@vmp/video-kit`.
 *
 * A template is a folder with an `index.tsx` that calls `registerVideo(Component)`.
 * The component receives `VideoProps` and nothing else: it must not fetch or read anything.
 */
export * from "./timing";
export * from "./motion";
export * from "./components";
export * from "./motion-components";
export * from "./sound";
export { registerVideo } from "./register";
