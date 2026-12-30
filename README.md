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
- Each item is added to the folio as its own line, showing the product sold, with the POS price, discount and VAT, and is invoiced
  at checkout. A *Ticket …* row above the items shows the POS ticket number. The folio gets a **POS Charges** button; the receipt shows the room and a guest signature
  line, but no VAT breakdown (the VAT is on the statement of account at checkout).
- Only folios that are not cancelled and where now is between check-in and check-out can be charged.

Accounting (VAT booked at checkout):
The POS session close leaves room-charge orders out of its journal entry, so no revenue, VAT or payment
is booked at the POS (stock moves are still valued by the session). The folio lines use
the sold product with its VAT and income account, and are marked as POS room charges, so the folio neither
delivers the product nor books its cost a second time; the folio invoice books revenue and output VAT when the guest checks out.
Before module version 19.0.1.3.0 the lines used the service product *Restaurant / POS Room Charge*, with the
item only in the description; existing lines keep it, so don't delete that product (archiving is fine).
Orders charged before module version 19.0.1.1.0 were booked the old way (revenue + VAT at the POS,
via the *Guest Ledger (Room Charges)* clearing account) and are still settled that way.

The module creates no records on install: set up the clearing account, journal, product and payment
method by hand, see [Manual setup after install](#manual-setup-after-install), step 5.

Tests: `docker compose -f compose.dev.yml run --rm odoo -d odoo -u pos_hotel_room_charge --test-tags /pos_hotel_room_charge --stop-after-init`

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
  Create it by hand with the secret from Sirvoy (see [Manual setup after install](#manual-setup-after-install),
  step 3); it is never stored in git.
  A missing or wrong token gets 403, and Sirvoy's periodic GET health check gets 200.
- When a callback has `bookingIsCheckedIn` (and is not cancelled or checked out), each room of the booking gets
  a new customer `<Sirvoy room name> - <guest name>` and an open (draft) folio:
  - Check-in is the moment the callback arrives, so POS room charges work right away. Check-out is the
    departure date at 12:00 (Asia/Manila).
  - The room line uses the Sirvoy room `quantity` and `price`. If those don't add up to `roomTotal`, the
    `roomTotal` is spread over the nights instead.
  - Additional items and `totalSurcharges` are added as service lines on the booking's first folio.
  - All Sirvoy amounts are treated as VAT-inclusive. The lines use a price-included copy of the product's
    tax, `<tax> (incl.)`, which is created when first needed.
  - Bookings from Expedia, Booking.com and Agoda are paid to the OTA: every line (room, additional items,
    surcharges) is created with unit price 0, and the room line's quantity is Sirvoy's `quantity`. The
    channel comes from `bookingSource`. For `bookingSource` "import", it comes from `internalComment`:
    "Import ID: EXP-…" is Expedia and "Import ID: AGO-…" is Agoda. The usual room line text (room, nights,
    Sirvoy booking) gets the guest's price added, rounded to whole PHP, for example
    `101, 3 night(s), Sirvoy booking 4711, Prepaid Agoda 5,422p`:
    - Expedia: `Prepaid Expedia 5,196p`, `roomTotal` / 0.86607
    - Booking.com: `Prepaid Booking.com 4,500p`, `roomTotal`
    - Agoda: `Prepaid Agoda 5,422p`, `roomTotal` / 0.83
- Rooms are matched by **Sirvoy Room Name** on the hotel room, or by the Odoo room name if that field is empty.
- Every callback is logged under Hotel Management → Configuration → **Sirvoy Webhook Events**. Repeated
  callbacks for the same booking room don't create a second folio. An error such as an unknown room creates
  nothing. Fix the cause, then click **Reprocess**. Sirvoy always gets 200 once the payload is stored, so
  it doesn't disable the webhook.
- Changes in Sirvoy after the folio exists (room moves, new dates, cancellation) are not synced. Adjust the
  folio by hand.

Install: `docker compose -f compose.dev.yml run --rm odoo -d odoo -i hotel_sirvoy_webhook --stop-after-init`
Tests: `docker compose -f compose.dev.yml run --rm odoo -d odoo -u hotel_sirvoy_webhook --test-tags /hotel_sirvoy_webhook --stop-after-init`

## Custom module: `product_combo_item_sequence` (Combo Item Order)

Adds a drag handle to the products inside a combo choice (**Point of Sale → Products → Combo Choices**),
e.g. the pizza toppings. The POS and new order lines follow that order after the POS is reloaded.

Install: `docker compose -f compose.dev.yml run --rm odoo -d odoo -i product_combo_item_sequence --stop-after-init`
Tests: `docker compose -f compose.dev.yml run --rm odoo -d odoo -u product_combo_item_sequence --test-tags /product_combo_item_sequence --stop-after-init`

## Custom module: `pos_combo_own_price` (Combo Choices at Original Price)

Adds **Charge each product's own price** to combo choices. Odoo normally charges every item of a choice
the price of its cheapest product plus a manual *Extra Price*; with the option on, each item costs its own
sales price and follows product price changes (after the POS is reloaded). Pricelists are not applied to it.

Example, pizza with toppings: a combo product *Pizza* (295) with two choices:

- *Pizza*: only the pizza, Maximum 1, Includes 1. The combo product's price is booked on it.
- *Toppings*: Maximum 99, Includes 0, **Charge each product's own price** on.

Install: `docker compose -f compose.dev.yml run --rm odoo -d odoo -i pos_combo_own_price --stop-after-init`
Tests: `docker compose -f compose.dev.yml run --rm odoo -d odoo -u pos_combo_own_price --test-tags /pos_combo_own_price --stop-after-init`

## Custom module: `pos_table_customer_name` (Customer Name on Table)

Shows the customer's name under the table number on the POS floor plan while the table has an open order
with a customer set. Several orders with different customers on one table are listed comma-separated;
long names are cut after three lines. Reload the POS after installing.

Install: `docker compose -f compose.dev.yml run --rm odoo -d odoo -i pos_table_customer_name --stop-after-init`

## Custom module: `pos_multi_cash_control` (Count Emergency like Cash)

Odoo only reconciles the first cash method of a POS. This module does the same for every other cash
method, so **Emergency** is handled like **Cash**:

- **Opening:** its own opening balance, prefilled with what was counted at the last closing.
- **Closing:** expected (opening + payments), counted (with the bill/coin counter) and difference. The
  POS's maximum allowed difference applies to it too.
- **Accounting:** the difference is booked on the method's own journal, against that journal's profit or
  loss account. Counts are logged on the session and shown on its form and in the Daily Sale report.
- Cash journals named **Emergency Restaurant** and **Emergency Sigbin Haus** are handled as
  **Emergency Replenish** at register close: exclude those orders from the closing sales summary,
  debit accounts `101002` and `101004` respectively, credit account `251001`, and omit sales and VAT
  for the emergency-paid portion from the closing entry. For split payments, the remaining portion
  stays as a sale with VAT. The account codes must exist in the POS company; emergency orders must
  be non-invoiced.

*Cash In/Out* still applies to the main Cash drawer only. A session closed without a count (from the
backend) books no Emergency difference. Reload the POS after installing.

Install: `docker compose -f compose.dev.yml run --rm odoo -d odoo -i pos_multi_cash_control --stop-after-init`
Tests: `docker compose -f compose.dev.yml run --rm odoo -d odoo -u pos_multi_cash_control --test-tags /pos_multi_cash_control --stop-after-init`

## Manual setup after install

None of our modules create configuration records, so after installing (`./setup.dev.sh`, `./setup.sh` or
the manual steps under Production) do the following in the Odoo web interface, in this order. The company
must already have its Philippine chart of accounts (`l10n_ph`). On an existing database most of this is
probably done already: check rather than create duplicates.

### 1. Developer mode
**Settings →** scroll to the bottom **→ Activate the developer mode.** Needed for System Parameters and
some account fields.

### 2. Hotel and Sales rights
The hotel modules don't put anyone in their groups, not even `admin`. Without them the Hotel Management
app only shows "Pdf Reports" or fails with "You are not allowed to access 'Reservation' (hotel.reservation)
records". Folios are sales orders, so hotel staff also need Sales rights.
1. **Settings → Users →** open the user (start with *Administrator*).
2. **Hotel Management:** Manager (or User for staff).
3. **Sales:** at least *User: Own Documents Only*.
4. Save. Repeat for every hotel user.

### 3. Sirvoy webhook token
Until this exists, every Sirvoy callback gets 403.
1. **Settings → Technical → Parameters → System Parameters → New.**
2. Key: `hotel_sirvoy_webhook.token`
3. Value: the secret from Sirvoy (the `?token=` part of the callback URL configured in Sirvoy).

### 4. Room types and rooms
1. **Hotel Management → Configuration → Room → Room Types:** create *Double*, *Twin*, *Suite* and *Bed*.
2. **Hotel Management → Configuration → Room → Rooms:** create each room. The **Sirvoy Room Name** must
   match the room name in Sirvoy exactly, otherwise Sirvoy check-ins fail with "unknown room".
   Also set the price and VAT on each room.

| Room name | Sirvoy Room Name | Type | Capacity |
|---|---|---|---|
| Room 01 | Double 01 | Double | 2 |
| Room 02 | Twin 02 | Twin | 2 |
| Room 03 | Double 03 | Double | 2 |
| Room 04 | Twin 04 | Twin | 2 |
| Room 05 | Twin 05 | Twin | 2 |
| Room 06 | Double 06 | Double | 2 |
| Room 07 | Double 07 | Double | 2 |
| Room 08 | Twin 08 | Twin | 2 |
| Room 09 | Double 09 | Double | 2 |
| Room 10 | Double 10 | Double | 2 |
| Suite | Suite | Suite | 4 |
| Bed 01 … Bed 24 | Bed 01 … Bed 24 | Bed | 1 |

35 rooms in total.

### 5. Charge to Room accounting (once per company)
1. **Clearing account** — **Accounting → Configuration → Chart of Accounts → New** (adds a row to the
   list): code: a free one next to *Liquidity Transfer* (`100201` in the Philippine chart, so e.g. `100202`); name
   *Guest Ledger (Room Charges)*; type **Current Assets**; then switch on the **Allow Reconciliation**
   toggle in that row. The toggle is only in this list, not on the account form.
2. **Journal** — **Accounting → Configuration → Journals → New:** name *Room Charges*, type **Bank**,
   **Sequence Prefix** `ROOM`. **Bank Account**: on a new journal you can leave it empty and Odoo
   creates one on save. If it is required (the journal was already saved), type *Room Charges* in it →
   **Create and edit...** → code: the next free one after *Bank* `100001` (e.g. `100002`), type
   **Bank and Cash** → save. Don't use *Guest Ledger (Room Charges)* here: it isn't offered (only Bank and
   Cash accounts are) and belongs on the payment method in step 3.
   The journal is not a real bank account: Odoo only lets a POS payment method use a Cash or
   a Bank journal, and a Cash journal can only belong to one POS. Room-charge orders post nothing to it
   (their revenue and VAT are booked by the folio invoice at checkout), so it stays empty. Odoo adds it
   to the Accounting dashboard; remove it from favourites there if it is in the way.
3. **Payment method** — **Point of Sale → Configuration → Payment Methods → New:** name *Charge to Room*,
   journal *Room Charges*, Outstanding Account *Guest Ledger (Room Charges)*, tick **Charge to Room**.
   Leave split transactions off: saving fails if it
   is on or if the journal is not a Bank journal.

### 6. POS setups and their payment methods
Each POS gets exactly four payment methods: its own **Cash** and **Emergency** (Odoo allows a cash
method in only one POS), and the shared **Card** and **Charge to Room**. Odoo creates none of these for
us: it only adds default methods when no payment method exists yet, and *Charge to Room* now does.
Below for the POS *Restaurant* and *Bar*; for another POS repeat its rows with its own name.

1. **POS** — **Point of Sale → Configuration → Point of Sales → New:** *Restaurant*, save; again for
   *Bar*. Use this menu, not the onboarding cards on the Point of Sale dashboard: those add an extra
   *Cash* and a *Customer Account* method.
2. **Journals** — **Accounting → Configuration → Journals → New**, one per row. Leave **Cash Account**
   empty: Odoo creates a *Bank and Cash* account with the journal's name on save.

   | Journal name | Type | Sequence Prefix |
   |---|---|---|
   | Cash Restaurant | Cash | `CSHR` |
   | Emergency Restaurant | Cash | `EMGR` |
   | Cash Bar | Cash | `CSHB` |
   | Emergency Bar | Cash | `EMGB` |

   Card uses the existing **Bank** journal and Charge to Room the *Room Charges* journal from step 5,
   so they need no new journal.
3. **Payment methods** — **Point of Sale → Configuration → Payment Methods → New**, one per row. The
   **Point of Sale** field on the form adds the method to the POS directly.

   | Name | Journal | Outstanding Account | Point of Sale |
   |---|---|---|---|
   | Cash | Cash Restaurant | – | Restaurant |
   | Emergency | Emergency Restaurant | – | Restaurant |
   | Cash | Cash Bar | – | Bar |
   | Emergency | Emergency Bar | – | Bar |
   | Card | Bank | Outstanding Receipts | Restaurant, Bar |

   Then open *Charge to Room* (step 5) and set its **Point of Sale** to *Restaurant, Bar*.
4. **Check** — **Point of Sale → Configuration → Settings →** select each POS **→ Payment Methods:** it
   must show exactly Cash, Emergency, Card and Charge to Room. Remove anything else. Close any open
   session of that POS before changing its payment methods.

### 7. Archive unused payment methods
**Point of Sale → Configuration → Payment Methods →** select the methods no POS uses (e.g. *Customer
Account*) **→ Actions → Archive.** Their past payments are kept.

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
     hotel,hotel_reservation,hotel_housekeeping,hotel_restaurant,report_hotel_reservation,report_hotel_restaurant,pos_restaurant,pos_hotel_room_charge,hotel_sirvoy_webhook,product_combo_item_sequence,pos_combo_own_price,pos_table_customer_name,pos_multi_cash_control
   ```
3. Start: `docker compose -f compose.prod.yml up -d`
4. Open https://intranet.eden.ph:8069, log in as `admin` / `admin` and **change the admin password immediately**.
5. Do the [Manual setup after install](#manual-setup-after-install): user rights, Sirvoy token,
   rooms, Charge to Room and the POS setups.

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
