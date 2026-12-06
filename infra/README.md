# Deployment

Production runs on the shared VM `amora-backend-server` in GCP project `lucid-authority-500816-m1`, next to the other apps there. PostgreSQL is the shared `db-server` (10.0.0.10, private address), database `vmp`, role `vmp`.

```
<domain> ──443──> nginx on the VM (Let's Encrypt)
                    └── 127.0.0.1:3020  web     (Next.js; forwards /api to api)
                          127.0.0.1:8020  api     (FastAPI)
                                          worker  (jobs: one at a time, at most 1.5 cores)
                    volume vmp-data: screenshots, videos, profile workspaces
                    └──5432──> db-server, database vmp (SSL only, from the private subnet)
```

Everything of this app on the VM lives in `/opt/vmp`, the nginx site `vmp`, the units `vmp-autodeploy.*` and the Docker project `vmp`. Nothing else on the VM belongs to it.

## How a deploy happens

1. Push to `main`.
2. GitHub Actions (`.github/workflows/ci.yml`) runs the API checks and the web checks, and builds both images at the same time. Image layers are cached in the registry.
3. When the checks pass, the `release` job points `api:latest` and `web:latest` at the commit.
4. `vmp-autodeploy.timer` on the VM polls those tags every 20 seconds. When one moves it runs `/opt/vmp/deploy.sh`: render `.env` from Secret Manager, pull, migrate once, `compose up -d`, wait for health.
5. With the repository variable `PROD_URL` set, the release job waits until `/api/health` and `/version.txt` report the commit.

CI has no SSH access to the VM. It authenticates to Google with Workload Identity Federation (provider `github-oidc-vmp`, service account `vmp-deployer`, locked to this repository); there are no keys in GitHub.

A job that a restart cuts off is picked up again within five minutes and counts as one attempt.

## Secrets and settings

Secrets are in Secret Manager with the prefix `VMP_`; `deploy.sh` strips the prefix and writes `/opt/vmp/.env` (root only) on every deploy.

| Secret | From |
| --- | --- |
| `VMP_DATABASE_URL`, `VMP_SESSION_SECRET`, `VMP_OWNER_PASSWORD` | generated at setup |
| `VMP_CLAUDE_CODE_OAUTH_TOKEN`, `VMP_UPLOAD_POST_API_KEY`, `VMP_ELEVENLABS_API_KEY`, `VMP_SENDGRID_API_KEY`, `VMP_GEMINI_API_KEY` | copied from the development `.env` |
| `VMP_APIFY_API_TOKEN`, `VMP_ELEVENLABS_VOICE_ID` | optional; empty until created |
| `VMP_GITHUB_TOKEN` | optional; read-only GitHub token for the agents' repository copies |

Read the owner password: `gcloud secrets versions access latest --secret=VMP_OWNER_PASSWORD`.

Change a secret: `echo -n <value> | gcloud secrets versions add VMP_<NAME> --data-file=-`, then run `sudo /opt/vmp/deploy.sh` on the VM or push a commit. A new secret also needs `roles/secretmanager.secretAccessor` for the VM's service account (access is per secret) and a line in `deploy.sh`.

Settings that are not secret (`OWNER_EMAIL`, `PUBLIC_BASE_URL`, `WEB_ORIGIN`) are in `/opt/vmp/config.env`, written by `provision.sh`.

## The scripts on the VM are copies

`deploy.sh`, `autodeploy.sh` and `docker-compose.yml` in `/opt/vmp` are copied by `infra/prod/provision.sh` and are **not** updated by a push. After changing them, copy the files from `infra/prod/` to the VM and run `sudo ./provision.sh <domain> <owner-email> vmp-media-prod` again; it is safe to repeat. Copy files with LF line endings: a CRLF shebang does not run on Linux.

SSH is through IAP only: `gcloud compute ssh amora-backend-server --zone us-central1-c --tunnel-through-iap`.

## The domain

1. Point an A record for the domain at `35.209.146.50`.
2. On the VM: `sudo ./provision.sh <domain> <owner-email> [bucket]`, then `sudo certbot --nginx -d <domain>`, then `sudo /opt/vmp/deploy.sh`.
3. In GitHub, set the repository variable `PROD_URL` to `https://<domain>`.

## Looking at it

```sh
sudo journalctl -u vmp-autodeploy -n 50      # what the last deploys did
cd /opt/vmp && sudo docker compose ps
cd /opt/vmp && sudo docker compose logs -f worker
curl -s localhost:8020/api/health            # includes the running commit
```

Problems that need the owner (a skipped slot, an account to reconnect, a Claude login that stopped working, a format waiting for approval) appear in the dashboard and are mailed to the owner through SendGrid.

## Rolling back

Point `latest` at an earlier commit's images; the VM follows within 20 seconds:

```sh
R=us-central1-docker.pkg.dev/lucid-authority-500816-m1/vmp
docker buildx imagetools create --tag $R/web:latest $R/web:<sha>
docker buildx imagetools create --tag $R/api:latest $R/api:<sha>
```

Migrations are not rolled back by this; a release whose migration removes something needs its own plan.

## Backups

The database is covered by the daily disk snapshots of `db-server`. Uploaded assets and finished videos are in the bucket `vmp-media-prod` (private; the app hands out signed links, which needs the VM's service account to hold Service Account Token Creator on itself). The `vmp-data` volume on the VM holds the agents' workspaces, with the template versions and repository copies, and has no backup of its own yet.

## A machine of its own

`infra/docker-compose.yml` with `infra/Caddyfile` runs the whole app on a VM that has nothing else on it (Caddy obtains the certificate). It was run locally with `DOMAIN=localhost`; production does not use it.
