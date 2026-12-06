#!/bin/bash
# One-time setup of this app on the shared VM. Run as root from a checkout of the
# repository's infra/prod folder: ./provision.sh <domain> <owner-email> [bucket]
# With a bucket, files are kept in that Google Cloud Storage bucket; without, on this disk.
# Safe to run again. Docker, nginx, certbot and gcloud are already on this VM; nothing of
# the other apps is touched.
set -euo pipefail
DOMAIN=${1:?usage: provision.sh <domain> <owner-email>}
OWNER_EMAIL=${2:?usage: provision.sh <domain> <owner-email>}
BUCKET=${3:-}
if [ -n "$BUCKET" ]; then
  STORAGE="STORAGE_BACKEND=gcs
GCS_BUCKET=$BUCKET"
else
  STORAGE="STORAGE_BACKEND=local"
fi
HERE=$(cd "$(dirname "$0")" && pwd)

echo "== /opt/vmp"
mkdir -p /opt/vmp
install -m 0640 "$HERE/docker-compose.yml" /opt/vmp/docker-compose.yml
install -m 0750 "$HERE/deploy.sh" "$HERE/autodeploy.sh" /opt/vmp/
umask 077
cat > /opt/vmp/config.env <<CONFIG
OWNER_EMAIL=$OWNER_EMAIL
PUBLIC_BASE_URL=https://$DOMAIN
WEB_ORIGIN=https://$DOMAIN
$STORAGE
CONFIG

echo "== nginx site"
if [ ! -e /etc/nginx/sites-available/vmp ] || ! grep -q "server_name $DOMAIN;" /etc/nginx/sites-available/vmp; then
  sed "s/__DOMAIN__/$DOMAIN/g" "$HERE/nginx-vmp.conf" > /etc/nginx/sites-available/vmp
fi
ln -sf /etc/nginx/sites-available/vmp /etc/nginx/sites-enabled/vmp
nginx -t && systemctl reload nginx

echo "== autodeploy timer"
cat > /etc/systemd/system/vmp-autodeploy.service <<'UNIT'
[Unit]
Description=Video Marketing pull-based autodeploy (redeploy when an image moves)
[Service]
Type=oneshot
ExecStart=/opt/vmp/autodeploy.sh
UNIT
cat > /etc/systemd/system/vmp-autodeploy.timer <<'UNIT'
[Unit]
Description=Poll Artifact Registry for new Video Marketing images
[Timer]
OnBootSec=1min
OnUnitActiveSec=20s
AccuracySec=1s
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable --now vmp-autodeploy.timer

echo "== done. When DNS points $DOMAIN here: certbot --nginx -d $DOMAIN"
