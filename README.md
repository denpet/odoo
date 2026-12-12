# Odoo 19 + OCA Hotel Management (Docker)

Odoo 19.0 Community with the OCA [vertical-hotel](https://github.com/OCA/vertical-hotel) modules
(`hotel`, `hotel_reservation`, `hotel_housekeeping`, `hotel_restaurant`, `report_hotel_reservation`, `report_hotel_restaurant`).

```
compose.dev.yml           dev stack   (Odoo + Postgres + Mailpit, http://localhost:8069)
compose.prod.yml          prod stack  (Odoo + Postgres + Caddy HTTPS on intranet.eden.ph)
config/odoo.dev.conf      dev Odoo config
config/odoo.prod.conf     prod Odoo config (secret, git-ignored; template: *.example)
.env.prod                 prod secrets (git-ignored; template: .env.prod.example)
caddy/                    Caddyfile, Dockerfile, certs.sh (self-signed edenCA TLS certs in ~/certs)
addons/vertical-hotel/    git clone of OCA/vertical-hotel, branch 19.0
addons/custom/            our own modules (tracked in this repo)
```

## Addons

```bash
git clone -b 19.0 https://github.com/OCA/vertical-hotel.git addons/vertical-hotel   # first time
git -C addons/vertical-hotel pull                                                  # update
```
Accounting: Community has no full Accounting app, so we use Odoo Mates' `om_account_accountant`
(LGPL-3), which turns the Invoicing app into a full **Accounting** app:
```bash
git clone -b 19.0 https://github.com/odoomates/odooapps.git addons/odoomates   # first time
docker compose -f compose.dev.yml run --rm odoo -d odoo -i om_account_accountant --stop-after-init
```
It adds financial reports (P&L, balance sheet, general ledger, trial balance, aged partner, tax
reports), assets, budgets, fiscal years/closing, follow-ups, reconciliation, recurring payments, cash
forecast, currency revaluation and bank statement import. Only install modules from this repo that
you need: it also contains unrelated apps (WhatsApp, hospital demo, themes).

To add another addon repo, clone it into `addons/<repo>` and append `/mnt/extra-addons/<repo>`
to `addons_path` in both Odoo config files.

Don't edit `addons/vertical-hotel/` directly: it is git-ignored and re-cloned, so changes there are lost.
Put fixes in an override module under `addons/custom/` instead, e.g. `hotel_reservation_eden`
(fixes the reservation line dialog not opening without dates, plus a clear "add a room" error).

## Custom module: `pos_hotel_room_charge` (POS Charge to Room)

Lets the POS (restaurant with tables or plain counter) charge an order to a checked-in guest's folio.

- POS payment screen → **Charge to Room** → pick the room/guest. It must be the only payment on the order;
  refunds work the same way and add negative lines.
- Each item is added to the folio as its own line, with the POS price, discount and VAT, and is invoiced
  at checkout. The folio gets a **POS Charges** button; the receipt shows the room and a guest signature
  line, but no VAT breakdown (the VAT is on the statement of account at checkout).
- Only folios that are not cancelled and where now is between check-in and check-out can be charged.

Accounting (VAT booked at checkout):
The POS session close leaves room-charge orders out of its journal entry, so no revenue, VAT or payment
is booked at the POS (stock moves are still valued by the session). The folio lines use the service
product *Restaurant / POS Room Charge* (so nothing is delivered twice) but carry the sold product's VAT
and income account; the folio invoice books revenue and output VAT when the guest checks out.
Orders charged before module version 19.0.1.1.0 were booked the old way (revenue + VAT at the POS,
via the *Guest Ledger (Room Charges)* clearing account) and are still settled that way.

On install it creates, per company: the clearing account, a *Room Charges* bank journal, the product and
the *Charge to Room* payment method, and adds the method to every POS **without an open session**.
For a POS that had a session open: close the session, then add *Charge to Room* under
Point of Sale → Configuration → Settings → Payment Methods.

Tests: `docker compose -f compose.dev.yml run --rm odoo -d odoo -u pos_hotel_room_charge --test-tags /pos_hotel_room_charge --stop-after-init`

## Custom module: `pos_eden_payment_methods` (fixed POS payment methods)

Every POS gets exactly these payment methods, no more:

| Method | Scope |
|---|---|
| Cash | own cash journal per POS (*Cash <POS name>*); Odoo allows a cash method in one POS only |
| Emergency | own cash journal per POS (*Emergency <POS name>*) |
| Card | shared, Odoo's default card method on the company *Bank* journal |
| Charge to Room | shared, from `pos_hotel_room_charge` |

It applies when a POS is created (onboarding cards or manually) and on every install/upgrade of the
module (so on every `./setup.sh` / `./setup.dev.sh` run) to each POS **without an open session**.
Methods no POS uses any more (Customer Account, ...) are archived; their past
payments stay. A POS with an open session is skipped with a warning in the log: close the session and
run the setup again.

Tests: `docker compose -f compose.dev.yml run --rm odoo -d odoo -u pos_eden_payment_methods --test-tags /pos_eden_payment_methods --stop-after-init`

## Custom module: `hotel_eden_rooms` (default rooms)

On install it creates the room types *Double*, *Twin*, *Suite* and *Bed* and Eden's 35 rooms, each with
its **Sirvoy Room Name** so Sirvoy check-ins find the room: Room 01–10 (Double 01, Twin 02, ...), Suite,
and Bed 01–24. The list is in `addons/custom/hotel_eden_rooms/hooks.py`. Default capacity: Double 2,
Twin 2, Suite 4, Bed 1. It runs on install only and skips any room whose Sirvoy Room Name already
exists, so rooms edited or deleted later are left alone.

## Custom module: `hotel_sirvoy_webhook` (Sirvoy check-in → folio)

Callback URL in Sirvoy (Settings → Sirvoy account → Booking event webhook, Sirvoy Pro):
`https://eden.ph/api/sirvoy?token=<secret>`. Sirvoy sends from 34.243.166.60, 52.18.11.99,
63.34.80.48, 54.194.0.85 and 2a05:d018:e34:5300::/56.

Path: Sirvoy → nginx on eden.ph (public) → `https://intranet.eden.ph:8069/api/sirvoy` (Caddy) → Odoo.
(Port 8069 is temporary until go-live, see Production; then use `https://intranet.eden.ph`.)
Only `/api/sirvoy` should be exposed publicly; the rest of Odoo stays internal. The nginx on eden.ph needs
to pass the query string, send SNI, and keep the intranet host name:
```nginx
location = /api/sirvoy {
    proxy_pass https://intranet.eden.ph:8069;   # no URI part: path and ?token= are passed unchanged
    proxy_ssl_server_name on;                  # Caddy requires SNI
    proxy_ssl_verify on;                       # check Caddy's certificate against edenCA
    proxy_ssl_trusted_certificate /etc/nginx/edenCA.crt;   # copy of ~/certs/edenCA.crt
    proxy_set_header Host intranet.eden.ph;    # Caddy routes by host name
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
}
```
The eden.ph server must resolve `intranet.eden.ph` to the Odoo server and reach its port 8069.

- The token is the system parameter `hotel_sirvoy_webhook.token` (Settings → Technical → System Parameters).
  It is set to a random value on install; replace it with the secret from Sirvoy. It is never stored in git.
  A missing or wrong token gets 403, and Sirvoy's periodic GET health check gets 200.
- When a callback has `bookingIsCheckedIn` (and is not cancelled or checked out), each room of the booking gets
  a new customer `<guest name> #<Sirvoy room name>` and an open (draft) folio:
  - Check-in is the moment the callback arrives, so POS room charges work right away. Check-out is the
    departure date at 12:00 (Asia/Manila).
  - The room line is the Sirvoy `roomTotal`, split over the nights.
  - Additional items and `totalSurcharges` are added as service lines on the booking's first folio.
  - All Sirvoy amounts are treated as VAT-inclusive. The lines use a price-included copy of the product's
    tax, `<tax> (incl.)`, which is created when first needed.
  - If the Sirvoy `bookingSource` is Expedia, Agoda or Booking.com, the guest has paid the OTA: every line
    (room, additional items, surcharges) is created with unit price 0.
- Rooms are matched by **Sirvoy Room Name** on the hotel room, or by the Odoo room name if that field is empty.
- Every callback is logged under Hotel Management → Configuration → **Sirvoy Webhook Events**. Repeated
  callbacks for the same booking room don't create a second folio. An error such as an unknown room creates
  nothing. Fix the cause, then click **Reprocess**. Sirvoy always gets 200 once the payload is stored, so
  it doesn't disable the webhook.
- Changes in Sirvoy after the folio exists (room moves, new dates, cancellation) are not synced. Adjust the
  folio by hand.

Install: `docker compose -f compose.dev.yml run --rm odoo -d odoo -i hotel_sirvoy_webhook --stop-after-init`
Tests: `docker compose -f compose.dev.yml run --rm odoo -d odoo -u hotel_sirvoy_webhook --test-tags /hotel_sirvoy_webhook --stop-after-init`

## Development

First run / update: `./setup.dev.sh`. It clones or updates the addon repos, creates and initialises
the dev database if needed, installs all modules (and runs `-u all` on later runs; skip that with
`--no-upgrade`), checks they are installed, and starts the stack. `--reset` wipes the dev database first.

Day to day:
```bash
docker compose -f compose.dev.yml up -d
```
Open http://localhost:8069 (database `odoo`, login `admin` / `admin`; DB manager master password `admin`).
Outgoing mail is caught by Mailpit: http://localhost:8025 (Odoo sends to `mailpit:1025`, set in
`config/odoo.dev.conf`; this only applies while no Outgoing Mail Server record exists in Settings).
Dev company: *Eden Resort* (placeholder details), Philippine chart of accounts (`l10n_ph`), PHP, 12% VAT;
POS setups *Restaurant* and *Bar*.
Python changes auto-reload; XML/QWeb are read from disk. After changing models/views run an upgrade:
```bash
docker compose -f compose.dev.yml run --rm odoo -d odoo -u hotel --stop-after-init
```
Reset everything: `docker compose -f compose.dev.yml down -v`.

## Production (intranet.eden.ph, internal network)

TLS: Caddy uses certificates from our own self-signed root CA **edenCA**. They are kept on the host
in `~/certs` (bind-mounted to `/certs`), so they survive container rebuilds:

| File | Validity | Replaced |
|---|---|---|
| `edenCA.crt` / `edenCA.key` | 10 years | when < 90 days remain |
| `intranet.eden.ph.crt` / `.key` | 90 days | when < 30 days remain (every 2 months) |

`caddy/certs.sh` runs when the Caddy container starts and then once a day. It reuses the files
in `~/certs` while they are valid (key matches, signed by edenCA, right host name, not expiring) and
only creates what is missing or expiring. After a new server certificate Caddy reloads itself; no
restart needed. To reuse existing certificates, put them in `~/certs` under the names above.
Check: `docker compose -f compose.prod.yml logs caddy | grep certs`.

**Client devices must trust edenCA**: install `~/certs/edenCA.crt` as a trusted root certificate
on every PC, tablet and phone that opens Odoo (Windows: *Trusted Root Certification Authorities*;
macOS: Keychain → *Always Trust*; Android/iOS: install CA certificate). Only `edenCA.crt` is
distributed; keep `edenCA.key` secret and backed up. A new CA (only after ~10 years, or if the key
is lost) must be distributed again.

`~/certs` is the home of the user running `docker compose` (`setup.sh` creates it). Don't run compose
with `sudo` — then `$HOME` is `/root` and a separate CA would be created in `/root/certs`.

Prerequisites
1. Internal clients must resolve `intranet.eden.ph` to the server's internal IP
   (internal DNS record, or a public A record pointing to the private IP).
2. Port 8069 open on the server for internal clients (and for the eden.ph nginx).

**Temporary until go-live:** Odoo is served only at https://intranet.eden.ph:8069 (Caddy site
`{$DOMAIN}:8069`, compose publishes 8069 only).
At go-live: change the Caddyfile site back to `{$DOMAIN}`, publish `443:443` instead
of 8069, update `web.base.url` (Settings → Technical → System Parameters) to
`https://intranet.eden.ph`, and point the eden.ph nginx `proxy_pass` at port 443.

Quick setup / update: run `./setup.sh` on the server. It clones or updates the addon repos, creates
`.env.prod` and `config/odoo.prod.conf` if they are missing, initialises the database on the first run,
installs all modules (and runs `-u all` on later runs; skip that with `--no-upgrade`), checks that every
module really is installed, and starts the stack. The manual steps below do the same thing.

Setup
1. `.env.prod` and `config/odoo.prod.conf` have been generated with random passwords. Adjust `workers` in `config/odoo.prod.conf`
   to the server (≈ CPU cores × 2 + 1).
2. Initialise the database (Philippine accounting, PHP). Edit `scripts/setup_company_ph.py` first
   (legal name, TIN, address). Demo data is off by default.
   ```bash
   C="docker compose -f compose.prod.yml"
   $C up -d db
   $C run --rm odoo -d odoo -i base --stop-after-init
   $C run --rm --entrypoint odoo odoo shell -d odoo --no-http --db_host=db --db_user=odoo \
     --db_password="$(grep ^POSTGRES_PASSWORD .env.prod | cut -d= -f2)" < scripts/setup_company_ph.py
   $C run --rm odoo -d odoo -i account,l10n_ph --stop-after-init
   $C run --rm odoo -d odoo --stop-after-init -i \
     hotel,hotel_reservation,hotel_housekeeping,hotel_restaurant,report_hotel_reservation,report_hotel_restaurant,pos_restaurant,pos_hotel_room_charge,pos_eden_payment_methods,hotel_sirvoy_webhook,hotel_eden_rooms
   ```
   Then create the POS setups from the Point of Sale app (Restaurant / Bar cards); each new POS
   automatically gets Cash, Emergency, Card and Charge to Room (and nothing else).
3. Start: `docker compose -f compose.prod.yml up -d`
4. Open https://intranet.eden.ph:8069, log in as `admin` / `admin` and **change the admin password immediately**.
5. Give users hotel access: **Settings → Users → (user) → Hotel Management: Manager or User**, plus
   **Sales** rights (folios are sales orders, so hotel staff also need a Sales group).
   The hotel modules don't assign these groups to anyone; without them the app only shows
   "Pdf Reports" or fails with "You are not allowed to access 'Reservation' (hotel.reservation)
   records". `hotel_reservation_eden` gives `admin` Hotel Management / Manager automatically;
   every other user still needs it set by hand.

The database manager is disabled in production (`list_db = False`).

Upgrade modules after `git pull`:
```bash
docker compose -f compose.prod.yml run --rm odoo -d odoo -u all --stop-after-init
docker compose -f compose.prod.yml restart odoo
```

Backups (database + filestore):
```bash
docker compose -f compose.prod.yml exec -T db pg_dump -U odoo -Fc odoo > odoo-$(date +%F).dump
docker compose -f compose.prod.yml run --rm --no-deps -v "$PWD":/backup --entrypoint tar odoo \
  czf /backup/filestore-$(date +%F).tgz -C /var/lib/odoo filestore
```
