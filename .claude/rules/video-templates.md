---
paths: ["packages/video-templates/**"]
---

# Video templates (Remotion)

- Output is vertical 9:16 at 1080×1920. Keep text and key visuals inside the platform safe area.
- A template takes all of its content as input props (script, timings, asset paths). It never fetches data or calls a service while rendering.
- Draw visuals in code first. Use a generated image only when code cannot produce the result. See ADR-0004.
- After changing a template, render a still or a short clip and look at the frames before saying it works.
