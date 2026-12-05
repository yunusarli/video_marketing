---
paths: ["apps/web/**"]
---

# Web app (Next.js)

- The web app talks only to our API. It never calls ElevenLabs, upload-post or Claude directly, and holds no secrets.
- API types are generated from the backend's OpenAPI schema. Do not hand-write request or response types.
- Every page sits under the hierarchy Project → Profile → Format, and its URL shows that path.
