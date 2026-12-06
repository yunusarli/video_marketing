#!/bin/bash
# Runs on the VM every 20 seconds via vmp-autodeploy.timer. Pull-based deploys: CI only
# pushes images; this box redeploys itself when api:latest or web:latest moves. CI has no
# SSH access to this machine, by design (same pattern as the other apps here).
set -euo pipefail
REG=us-central1-docker.pkg.dev/lucid-authority-500816-m1/vmp
digest() {
  gcloud artifacts docker images describe "$REG/$1:latest" \
    --format='value(image_summary.digest)' 2>/dev/null || echo unknown
}
WANT="$(digest api) $(digest web)"
case "$WANT" in *unknown*) exit 0 ;; esac   # not both images pushed yet
HAVE=$(cat /opt/vmp/.deployed-digest 2>/dev/null || echo none)
if [ "$WANT" != "$HAVE" ]; then
  echo "new images $WANT (was $HAVE): deploying"
  /opt/vmp/deploy.sh
  echo "$WANT" > /opt/vmp/.deployed-digest
fi
