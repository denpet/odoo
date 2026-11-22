#!/bin/sh
# Make sure the certificates exist before Caddy starts, then check them once a day and reload Caddy
# when certs.sh has issued a new server certificate.
set -eu

CRT=${CERTS_DIR:-/certs}/$DOMAIN.crt

certs.sh

fingerprint() { openssl x509 -in "$CRT" -noout -fingerprint -sha256 2>/dev/null || true; }

(
  while sleep 86400; do
    before=$(fingerprint)
    certs.sh || { echo "[certs] check failed, retrying tomorrow"; continue; }
    if [ "$(fingerprint)" != "$before" ]; then
      echo "[certs] new certificate, reloading Caddy"
      caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile --force \
        || echo "[certs] reload failed: restart the caddy container"
    fi
  done
) &

exec "$@"
