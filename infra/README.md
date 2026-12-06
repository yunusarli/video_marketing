# Deployment

One Linux VM on GCP runs everything except PostgreSQL, which is the existing database.

| Container | Image | Does |
| --- | --- | --- |
| `migrate` | `Dockerfile.api` | Applies database migrations, then exits |
| `api` | `Dockerfile.api` | The FastAPI app on port 8000 (internal) |
| `worker` | `Dockerfile.api` | The job worker: scheduler tick, production, publishing, weekly loop |
| `web` | `Dockerfile.web` | The dashboard on port 3000 (internal); forwards `/api` to `api` |
| `caddy` | `caddy:2` | HTTPS on ports 80 and 443 for `DOMAIN`, in front of `web` |

The API image holds Python, Node, ffmpeg, the libraries Chrome needs and the downloaded Chrome Headless Shell, because rendering and the agents run inside the API and worker containers.

## First deployment

1. Create the VM (Debian or Ubuntu, 4 vCPU and 16 GB is comfortable for two parallel renders) and install Docker with the compose plugin.
2. Point the domain's A record at the VM. Open ports 80 and 443.
3. Clone the repository and create `.env` from `.env.example`. Set at least:
   - `OWNER_EMAIL`, `OWNER_PASSWORD`, `SESSION_SECRET`
   - `DATABASE_URL` for the existing PostgreSQL, in the form `postgresql+psycopg://user:password@host:5432/dbname`
   - `CLAUDE_CODE_OAUTH_TOKEN` (from `claude setup-token`) or `ANTHROPIC_API_KEY`
   - `UPLOAD_POST_API_KEY`, `ELEVENLABS_API_KEY`, and `APIFY_API_TOKEN` if scraping is used
   - `DOMAIN`
4. Start it:

   ```sh
   docker compose -f infra/docker-compose.yml --env-file .env up -d --build
   ```

5. Open `https://<DOMAIN>` and log in.

## Files

By default, uploaded screenshots and finished videos are kept in the `vmp-data` volume and served by the API through signed links under `https://<DOMAIN>/api/files/...`. Videos kept this way are uploaded to upload-post as files; a video in a bucket is handed over as a signed link.

To keep them in a bucket instead, set `STORAGE_BACKEND=gcs` and `GCS_BUCKET=<name>`. The VM's service account needs **Storage Object Admin** on the bucket and **Service Account Token Creator** on itself, which is what lets it sign download links without a key file.

Profile workspaces (templates, their versions, each video's working folder) always live in the `vmp-data` volume under `/data/workspaces`. Back this volume up: template versions are not stored anywhere else.

## Updating

```sh
git pull
docker compose -f infra/docker-compose.yml --env-file .env up -d --build
```

`migrate` runs first on every start, so a new migration is applied before the API and the worker come up.

## Looking at it

```sh
docker compose -f infra/docker-compose.yml logs -f worker
docker compose -f infra/docker-compose.yml ps
```

`GET /api/health` reports which services are configured. Problems that need the owner (a failed slot, an account that must be reconnected, a missing Claude login) appear as notifications in the dashboard.

## What was verified

- The whole compose file was run on a development machine with `DOMAIN=localhost`, a scratch database and no service keys: migrations applied, the API, worker, web app and Caddy came up, login and pages worked over HTTPS, an uploaded screenshot was served through its signed link, and the chat stream arrived uncompressed.
- A video renders inside the API image.
- Not run yet: Caddy obtaining a certificate for a real domain, and the bucket storage against a real bucket.
