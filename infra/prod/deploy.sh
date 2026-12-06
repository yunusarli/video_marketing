#!/bin/bash
# Runs ON the VM as root: /opt/vmp/deploy.sh
# Renders .env from Secret Manager (VMP_* -> plain names) and config.env, pulls the
# images, migrates once, starts or updates the stack and waits for health.
set -euo pipefail
REG=us-central1-docker.pkg.dev/lucid-authority-500816-m1/vmp
export API_IMAGE=$REG/api:latest WEB_IMAGE=$REG/web:latest
cd /opt/vmp

# Secrets exist only on this machine, root-readable, never in logs.
umask 077
: > .env.new
for s in DATABASE_URL SESSION_SECRET OWNER_PASSWORD CLAUDE_CODE_OAUTH_TOKEN \
         UPLOAD_POST_API_KEY ELEVENLABS_API_KEY; do
  # tr: defend against CR-polluted secret versions created from Windows.
  printf '%s=%s\n' "$s" \
    "$(gcloud secrets versions access latest --secret="VMP_$s" | tr -d '\015')" >> .env.new
done
# Optional: rendered empty when the secret does not exist yet.
for s in SENDGRID_API_KEY APIFY_API_TOKEN GEMINI_API_KEY ANTHROPIC_API_KEY \
         ELEVENLABS_VOICE_ID; do
  printf '%s=%s\n' "$s" \
    "$(gcloud secrets versions access latest --secret="VMP_$s" 2>/dev/null | tr -d '\015' || true)" \
    >> .env.new
done
# Plain settings of this installation: OWNER_EMAIL, PUBLIC_BASE_URL, WEB_ORIGIN, ...
cat config.env >> .env.new
mv .env.new .env

# Another project's poller on this box prunes images every minute, which can kill a pull
# in flight. Retry past it.
pull() {
  local n
  for n in 1 2 3 4 5; do
    docker pull -q "$1" >/dev/null && return 0
    echo "pull attempt $n failed; retrying"
    sleep 4
  done
  return 1
}
pull "$API_IMAGE"
pull "$WEB_IMAGE"

docker compose run --rm --no-deps -T api \
  uv run --no-sync --directory apps/api alembic upgrade head

docker compose up -d --remove-orphans

for i in $(seq 1 40); do
  if curl -fsS localhost:8020/api/health >/dev/null 2>&1 \
     && curl -fsS -o /dev/null localhost:3020/login 2>/dev/null; then
    echo "DEPLOY-OK $(curl -fsS localhost:8020/api/health)"
    exit 0
  fi
  sleep 2
done
echo 'DEPLOY FAILED: health check never passed'
docker compose logs --tail 60 api web
exit 1
