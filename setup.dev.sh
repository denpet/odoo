#!/usr/bin/env bash
# Development setup / update for Odoo 19 + hotel modules (compose.dev.yml).
# Safe to run again: first run initialises the database, later runs update addons and modules.
#
#   ./setup.dev.sh                install / update everything and start the stack
#   ./setup.dev.sh --no-upgrade   skip "-u all" on an existing database (faster)
#   ./setup.dev.sh --reset        delete the dev database and filestore first, then set up from scratch
set -euo pipefail

cd "$(dirname "$0")"

DB=odoo
DB_PASSWORD=${POSTGRES_PASSWORD:-odoo}   # same default as compose.dev.yml
C="docker compose -f compose.dev.yml"
UPGRADE=1
RESET=0
for arg in "$@"; do
  case "$arg" in
    --no-upgrade) UPGRADE=0 ;;
    --reset) RESET=1 ;;
    *) echo "Unknown option: $arg" >&2; exit 2 ;;
  esac
done

# Keep in sync with MODULES in setup.sh
MODULES=(
  account l10n_ph om_account_accountant
  hotel hotel_reservation hotel_housekeeping hotel_restaurant
  report_hotel_reservation report_hotel_restaurant
  hotel_reservation_eden
  pos_restaurant pos_hotel_room_charge hotel_sirvoy_webhook
  product_combo_item_sequence pos_combo_own_price pos_table_customer_name pos_multi_cash_control
)

log() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
die() { printf '\n\033[1;31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

command -v docker >/dev/null || die "docker is not installed"
docker compose version >/dev/null 2>&1 || die "docker compose plugin is not installed"
command -v git >/dev/null || die "git is not installed"

# --- 1. Addon repositories (git-ignored, so they are not part of this repo) -------------------
clone_or_pull() {  # <dir> <url>
  if [[ -d "$1/.git" ]]; then
    log "Updating $1"
    git -C "$1" pull --ff-only
  else
    log "Cloning $2 into $1"
    git clone -b 19.0 "$2" "$1"
  fi
}
clone_or_pull addons/vertical-hotel https://github.com/OCA/vertical-hotel.git
clone_or_pull addons/odoomates     https://github.com/odoomates/odooapps.git

# --- 2. Database --------------------------------------------------------------------------------
if (( RESET )); then
  log "Resetting: removing dev containers and volumes"
  $C down -v
fi

log "Pulling images and starting PostgreSQL"
$C pull
$C up -d --wait db

psql() { $C exec -T db psql -U odoo -d "$1" -tAc "$2"; }

initialised=0
if [[ "$(psql postgres "select 1 from pg_database where datname='$DB'")" == 1 ]] \
   && [[ "$(psql "$DB" "select 1 from information_schema.tables where table_name='ir_module_module'")" == 1 ]]; then
  initialised=1
fi

# Stop the dev server so module installs don't race with a running instance
$C stop odoo >/dev/null 2>&1 || true

odoo() { $C run --rm odoo -d "$DB" --stop-after-init "$@"; }

if (( ! initialised )); then
  log "New database: installing base"
  odoo -i base

  log "Setting company to Eden Resort / Philippines / PHP"
  $C run --rm -T --entrypoint odoo odoo shell -d "$DB" --no-http \
    --db_host=db --db_user=odoo --db_password="$DB_PASSWORD" < scripts/setup_company_ph.py
fi

# --- 3. Modules --------------------------------------------------------------------------------
# Odoo silently ignores module names it cannot find, so the result is verified below.
log "Installing modules: ${MODULES[*]}"
odoo -i "$(IFS=,; echo "${MODULES[*]}")"

if (( initialised && UPGRADE )); then
  log "Upgrading all modules (-u all)"
  odoo -u all
fi

list=$(printf "'%s'," "${MODULES[@]}"); list=${list%,}
missing=$(psql "$DB" "select name from unnest(array[$list]) as name
  where name not in (select name from ir_module_module where state='installed')")
[[ -z "$missing" ]] || die "These modules are NOT installed: $(echo $missing). Check the output above."

currencies=$(psql "$DB" "select string_agg(distinct cur.name, ',') from res_company c
  join res_currency cur on cur.id = c.currency_id")
[[ "$currencies" == PHP ]] || die "Company currency is $currencies, not PHP. Run scripts/fix_currency_php.py (see its header)."

# --- 4. Start --------------------------------------------------------------------------------
log "Starting the dev stack"
$C up -d

log "Done. Open http://localhost:8069 (database $DB, login admin / admin); mail: http://localhost:8025"
if (( ! initialised )); then
  cat <<EOF
First-time steps:
  - Create the rooms, the Charge to Room payment method and the POS setups (README: Manual setup after install).
Logs: $C logs -f odoo
EOF
fi
