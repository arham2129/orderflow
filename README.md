# OrderFlow

[![Verify](https://github.com/arham2129/orderflow/actions/workflows/verify.yml/badge.svg)](https://github.com/arham2129/orderflow/actions/workflows/verify.yml) · [Mobile view](docs/mobile.png) · [OpenAPI](docs/openapi.yml) · [Tests](core/test_orders.py)

Reserve inventory without overselling. A Django order system with PostgreSQL row locks, signed payment webhooks and automatic hold expiry.

[Watch the 18-second dashboard walkthrough](docs/tour.mp4) · Captioned MP4 using project screenshots

![OrderFlow dashboard with fictional demo data](docs/desktop.png)

## Run the demo

From a clone with Docker Compose v2, run

```sh
docker compose up --build
```

Open [localhost:8422](http://127.0.0.1:8422/) and sign in with **demo** / **demo-local**. Setup migrates PostgreSQL and seeds fictional records on first start. Use a fresh browser profile for each application if running several at once, as localhost cookies can be shared across ports.

## Try a reservation

1. Choose a warehouse and reserve two units. Notice the lower available quantity. The hold lasts 15 minutes.
2. The demo user is staff. Choose **Mark paid** to record a manual settlement, then open the PDF receipt. If the worker is still rendering it, retry shortly.
3. Confirm a refund and check that the units return to the same warehouse. Regular buyers see only their own orders and cannot settle or refund them.

## What happens under contention

```mermaid
stateDiagram-v2
  [*] --> Held: lock stock and decrement
  Held --> Paid: verified amount before expiry
  Held --> Expired: return units
  Paid --> Refunded: return units
```

```mermaid
erDiagram
  WAREHOUSE ||--o{ STOCK : stores
  PRODUCT ||--o{ STOCK : identifies
  STOCK ||--o{ ORDER : reserves
  USER ||--o{ ORDER : buys
  ORDER ||--|{ EVENT : records
```

[The reservation service](core/services.py) locks one stock row in a PostgreSQL transaction. Waiting buyers see the committed balance when they acquire the lock. Stock, order and audit rows commit together. The integer total snapshots the purchase price in whole PKR. Redis caches the warehouse list for 60 seconds. Availability always comes from PostgreSQL.

Run `pytest -q -k no_oversell` to repeat the local concurrency test. With 16 workers submitting 100 attempts for 10 units, 10 orders succeeded and 0 units remained. The test asserts both counts and closes each thread's connection. This is a correctness test, not a throughput measurement.

## Payment boundary

Set `PAYMENT_SECRET` before starting Compose to enable the simulated payment gateway. Sign the exact bytes of a JSON object with fields `order` (UUID), `reference` (unique transaction ID) and `amount` (whole PKR). POST the bytes to `/api/payments/` with a hex HMAC-SHA256 in `X-Signature`.

```python
import hashlib, hmac, json, os

body = json.dumps({"order": order_id, "reference": "txn-104", "amount": total}).encode()
signature = hmac.new(os.environ["PAYMENT_SECRET"].encode(), body, hashlib.sha256).hexdigest()
```

A matching retry returns the existing order. Conflicting references and late payments fail. Settlement queues a Celery job via RabbitMQ after commit. A minute-by-minute sweep expires holds and retries missing receipts. The API models one line per order. Refunds update the ledger and inventory only. No money changes hands. Product, warehouse and stock setup is available through Django admin.

## API and local development

[Swagger UI](http://127.0.0.1:8422/docs/) loads assets from a CDN. The [schema](docs/openapi.yml) also works offline. The browser uses Django sessions and CSRF protection. API clients can POST a JSON username and password to `/api/token/`, send the access token as `Authorization: Bearer <token>`, and exchange the refresh token at `/api/refresh/`.

For development without containers, use Python 3.12 in a virtual environment and a local PostgreSQL database named `orderflow`. Set `PGHOST`, `PGPORT`, `PGUSER`, `PGPASSWORD` and optionally `PGDATABASE`. The test role needs permission to create a disposable database. Run from the repository root.

```sh
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py seed
python -m pytest -q
python -m daphne -b 127.0.0.1 -p 8422 core.asgi:application
```

Without a broker, tasks run inline and scheduled work needs a manual trigger. Run `python manage.py shell -c "from core.tasks import maintain; maintain()"` or start the Compose stack. Compose runs a single Celery worker with embedded Beat. Keep one scheduler when scaling workers. Tests run with local defaults and real PostgreSQL. The [workflow](.github/workflows/verify.yml) also checks migrations, the API contract, Compose startup and Celery connectivity.

Use `python manage.py createsuperuser` for local administration at `/admin/`. To stop the container stack while preserving data, run `docker compose down`.

## Scope

An independent portfolio project. The Compose profile is for loopback use with disposable data. Before hosting, remove demo seeding, replace demo secrets and database credentials, configure allowed hosts and HTTPS, isolate internal services, serve static files separately and run Django's deployment checks. No live customer data or production deployment is implied.
