#!/bin/sh
# Self-signed "edenCA" root CA + server certificate for $DOMAIN, kept in $CERTS_DIR (default /certs,
# bind-mounted from ~/certs on the host). Safe to run any time: existing certificates are reused
# while they are valid, and only missing, invalid or soon-expiring ones are (re)created.
#
#   edenCA.crt / edenCA.key       root CA, valid 10 years; replaced when < 90 days remain
#                                 (install edenCA.crt as a trusted root on the client PCs)
#   $DOMAIN.crt / $DOMAIN.key     server certificate, valid 90 days; replaced when < 30 days remain,
#                                 i.e. a new one every 2 months
set -eu

DIR=${CERTS_DIR:-/certs}
DOMAIN=${DOMAIN:?DOMAIN is not set}
CA_NAME=edenCA
CA_DAYS=3650
CA_RENEW_DAYS=90
LEAF_DAYS=90
LEAF_RENEW_DAYS=30

CA_CRT=$DIR/$CA_NAME.crt
CA_KEY=$DIR/$CA_NAME.key
CRT=$DIR/$DOMAIN.crt
KEY=$DIR/$DOMAIN.key

log() { echo "[certs] $*"; }

mkdir -p "$DIR"
umask 077
# New files belong to whoever owns the certs directory on the host, not to root.
OWNER=$(stat -c %u:%g "$DIR")

# Install a freshly written file: owner of $DIR, given mode, atomic rename.
install_file() {  # <tmp> <dest> <mode>
  chown "$OWNER" "$1" 2>/dev/null || true
  chmod "$3" "$1"
  mv -f "$1" "$2"
}

# The certificate's public key equals the private key's public key.
key_matches() {  # <crt> <key>
  [ "$(openssl x509 -in "$1" -noout -pubkey 2>/dev/null)" = \
    "$(openssl pkey -in "$2" -pubout 2>/dev/null)" ]
}

valid_for() {  # <crt> <days>
  openssl x509 -in "$1" -noout -checkend $(( $2 * 86400 )) >/dev/null 2>&1
}

expiry() { openssl x509 -in "$1" -noout -enddate | cut -d= -f2; }

ca_ok() {
  [ -s "$CA_CRT" ] && [ -s "$CA_KEY" ] || { log "$CA_NAME: not found"; return 1; }
  key_matches "$CA_CRT" "$CA_KEY" || { log "$CA_NAME: key does not match certificate"; return 1; }
  openssl x509 -in "$CA_CRT" -noout -ext basicConstraints 2>/dev/null | grep -q 'CA:TRUE' \
    || { log "$CA_NAME: not a CA certificate"; return 1; }
  valid_for "$CA_CRT" "$CA_RENEW_DAYS" \
    || { log "$CA_NAME: expires within $CA_RENEW_DAYS days ($(expiry "$CA_CRT"))"; return 1; }
}

leaf_ok() {
  [ -s "$CRT" ] && [ -s "$KEY" ] || { log "$DOMAIN: not found"; return 1; }
  key_matches "$CRT" "$KEY" || { log "$DOMAIN: key does not match certificate"; return 1; }
  openssl verify -CAfile "$CA_CRT" "$CRT" >/dev/null 2>&1 \
    || { log "$DOMAIN: not signed by the current $CA_NAME"; return 1; }
  openssl x509 -in "$CRT" -noout -checkhost "$DOMAIN" 2>/dev/null | grep -q 'does match' \
    || { log "$DOMAIN: certificate is for another host name"; return 1; }
  valid_for "$CRT" "$LEAF_RENEW_DAYS" \
    || { log "$DOMAIN: expires within $LEAF_RENEW_DAYS days ($(expiry "$CRT"))"; return 1; }
}

create_ca() {
  log "Creating root CA $CA_NAME (valid $CA_DAYS days)"
  openssl ecparam -genkey -name secp384r1 -noout -out "$CA_KEY.tmp"
  openssl req -x509 -new -sha384 -key "$CA_KEY.tmp" -days "$CA_DAYS" \
    -subj "/CN=$CA_NAME/O=Eden Resort" \
    -addext "basicConstraints=critical,CA:TRUE,pathlen:0" \
    -addext "keyUsage=critical,keyCertSign,cRLSign" \
    -addext "subjectKeyIdentifier=hash" \
    -out "$CA_CRT.tmp"
  install_file "$CA_KEY.tmp" "$CA_KEY" 600
  install_file "$CA_CRT.tmp" "$CA_CRT" 644
  log "NEW ROOT CA: install $CA_CRT as a trusted root on every client device"
}

create_leaf() {
  log "Issuing certificate for $DOMAIN (valid $LEAF_DAYS days)"
  ext=$(mktemp)
  cat > "$ext" <<EOF
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature
extendedKeyUsage=serverAuth
subjectAltName=DNS:$DOMAIN
subjectKeyIdentifier=hash
authorityKeyIdentifier=keyid
EOF
  csr=$(mktemp)
  openssl ecparam -genkey -name prime256v1 -noout -out "$KEY.tmp"
  openssl req -new -sha256 -key "$KEY.tmp" -subj "/CN=$DOMAIN" -out "$csr"
  openssl x509 -req -sha256 -in "$csr" -CA "$CA_CRT" -CAkey "$CA_KEY" \
    -set_serial "0x$(openssl rand -hex 16)" -days "$LEAF_DAYS" -extfile "$ext" \
    -out "$CRT.tmp" 2>/dev/null
  rm -f "$ext" "$csr"
  install_file "$KEY.tmp" "$KEY" 600
  install_file "$CRT.tmp" "$CRT" 644
}

ca_ok || create_ca
leaf_ok || create_leaf
log "$CA_NAME valid until $(expiry "$CA_CRT"); $DOMAIN valid until $(expiry "$CRT")"
