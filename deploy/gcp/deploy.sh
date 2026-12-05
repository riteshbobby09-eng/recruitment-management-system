#!/usr/bin/env bash
# Deploy one commit on the RMS VM. Rolls back to the previous commit if the new one is unhealthy.
# Called by .github/workflows/cd-gcp.yml:  git show <sha>:deploy/gcp/deploy.sh | sudo bash -s -- <sha>
set -euo pipefail
SHA="${1:?usage: deploy.sh <commit-sha>}"
cd /opt/rms
COMPOSE="docker compose -f docker-compose.yml -f deploy/gcp/docker-compose.prod.yml"
log() { echo "[deploy $(date -u +%H:%M:%S)] $*"; }

healthy() {
  for _ in $(seq 1 60); do
    status=$(docker inspect -f '{{.State.Health.Status}}' rms-backend-1 2>/dev/null || true)
    running=$($COMPOSE ps --status running -q | wc -l)
    if [ "$status" = healthy ] && [ "$running" -ge 3 ]; then return 0; fi
    sleep 5
  done
  return 1
}

release() {
  git checkout -q --detach "$1"
  $COMPOSE up -d --build --remove-orphans
}

git fetch -q origin
PREV=$(git rev-parse HEAD)
log "current ${PREV:0:7} -> target ${SHA:0:7}"

if release "$SHA" && healthy; then
  log "release ${SHA:0:7} is healthy"
  docker image prune -f >/dev/null
  exit 0
fi

log "release ${SHA:0:7} is unhealthy - rolling back to ${PREV:0:7}"
if release "$PREV" && healthy; then
  log "rolled back to ${PREV:0:7}"
else
  log "ROLLBACK FAILED - check: $COMPOSE logs"
fi
exit 1
