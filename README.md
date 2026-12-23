# FlyRank – Usage Metering and Billing Engine

## 1. Project Overview

FlyRank is a multi-tenant usage metering and billing backend built with Python, FastAPI and PostgreSQL. It records API and AI token usage, calculates usage costs, enforces monthly quotas and integrates with Stripe test-mode subscriptions.

The project demonstrates backend engineering concepts including tenant isolation, idempotent request processing, database transactions, subscription management, webhook verification, background jobs and automated testing.

## 2. Features

- Multi-tenant API authentication using tenant API keys.
- Idempotent usage recording using the `Idempotency-Key` request header.
- Free and Pro subscription plans.
- Monthly API-call and AI-token quota enforcement.
- Usage cost calculations using integer micro-USD values.
- Separate tracking of input, cached input, output and reasoning tokens.
- Monthly usage and cost summaries.
- Stripe test-mode Checkout integration.
- Stripe webhook signature verification and duplicate-event protection.
- Background job processing with retries and permanent-failure logging.
- PostgreSQL persistence and Alembic database migrations.
- Automated tests using Pytest and code checks using Ruff.

## 3. Architecture

The application uses a layered architecture:

```text
Client
  |
  v
FastAPI routes and request validation
  |
  v
Authentication and application services
  |
  +----------------------+----------------------+
  |                      |                      |
  v                      v                      v
Usage and quota       Billing and           Background job
services              Stripe services       worker
  |                      |                      |
  +----------------------+----------------------+
                         |
                         v
                 Repositories / SQLAlchemy
                         |
                         v
                    PostgreSQL
```

Stripe sends signed webhook events to the application. Supported events are stored and processed through the background job system.

## 4. Technology Stack

| Component | Technology |
|---|---|
| Language | Python 3.11 |
| API framework | FastAPI |
| Database | PostgreSQL 16 |
| ORM | SQLAlchemy |
| Migrations | Alembic |
| Payments | Stripe test mode |
| Background processing | Database-backed worker |
| Testing | Pytest |
| Code quality | Ruff |
| Local infrastructure | Docker Compose |

## 5. Subscription Plans

The application seeds two plans:

| Plan | API calls per month | AI tokens per month | Monthly price |
|---|---:|---:|---:|
| Free | 1,000 | 100,000 | $0.00 |
| Pro | 10,000 | 1,000,000 | $19.00 |

These are application plan settings. Stripe price configuration is managed separately through Stripe test mode.

## 6. Prerequisites

Install the following before setting up the project:

- Python 3.11
- Docker Desktop with Docker Compose
- Git
- A Stripe account for test-mode billing integration
- Stripe CLI for local webhook testing

## 7. Local Installation (Windows PowerShell)

### 7.1 Clone the repository

```powershell
git clone https://github.com/DataCrafter20/flyrank-usage-metering-billing.git
cd flyrank-usage-metering-billing
```

### 7.2 Create and activate a virtual environment

```powershell
py -3.11 -m venv billing
.\billing\Scripts\Activate.ps1
```

If PowerShell blocks script activation, run the following for the current terminal session:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\billing\Scripts\Activate.ps1
```

### 7.3 Install dependencies

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 7.4 Configure environment variables

Create a local environment file from the example:

```powershell
Copy-Item .env.example .env
```

Edit `.env` and configure the PostgreSQL credentials, database URL, Stripe test secret key and Stripe webhook signing secret.

Never commit `.env` or expose its contents. The `.env.example` file contains placeholders only.

### 7.5 Start PostgreSQL

```powershell
docker compose up -d db
docker compose ps
```

Wait until the database reports a healthy status before continuing.

### 7.6 Apply database migrations

```powershell
alembic upgrade head
```

This creates or updates the database schema using the Alembic migrations.

### 7.7 Seed subscription plans

```powershell
python .\scripts\seed_plans.py
```

This creates or updates the Free and Pro plan records. The seed operation can be run again safely.

### 7.8 Create a tenant

```powershell
python .\scripts\create_tenant.py "Demo Tenant"
```

The script displays the tenant ID and generated API key. Save the API key securely when it is displayed because it cannot be retrieved from this output again.

Do not put real tenant API keys in source code, documentation, screenshots or Git commits.

## 8. Running the Application

The API and background worker run as separate processes. PostgreSQL must be running before either process starts.

### 8.1 Start the FastAPI server

Open a PowerShell terminal, activate the virtual environment and run:

```powershell
python -m uvicorn app.main:app --reload
```

The API is available at `http://localhost:8000`.

Interactive API documentation is available at `http://localhost:8000/docs`.

### 8.2 Start the background worker

Open another PowerShell terminal, activate the same virtual environment and run:

```powershell
python -m app.workers.run_worker
```

The worker continuously checks for available background jobs every five seconds.

To process at most one available job and exit:

```powershell
python -m app.workers.run_worker --once
```

To change the polling interval:

```powershell
python -m app.workers.run_worker --poll-interval 10
```

The worker uses retries for failed jobs. Jobs that exhaust their configured attempts produce structured JSON application-log alerts containing the job ID, job type, tenant ID when available, attempt count, error and timestamp.

### 8.3 Configure Stripe webhook forwarding

For local Stripe integration testing, start the Stripe CLI listener in another terminal:

```powershell
stripe listen --events checkout.session.completed,customer.subscription.updated,customer.subscription.deleted --forward-to localhost:8000/webhooks/stripe
```

Copy the webhook signing secret displayed by Stripe CLI into the local `.env` file as `STRIPE_WEBHOOK_SECRET`, then restart the API if necessary.

Keep Stripe credentials and webhook signing secrets private. Use Stripe test-mode credentials only.

## 9. Running Tests and Code Quality Checks

Run the automated test suite from the project root:

```powershell
python -m pytest -q
```

Run Ruff checks:

```powershell
ruff check .
```

These commands run the automated tests and check the codebase for linting issues, respectively.

## 10. API Endpoints

| Method | Endpoint | Purpose | Authentication |
|---|---|---|---|
| GET | `/health` | Check application and database health | Public |
| GET | `/tenants/me` | Retrieve the authenticated tenant | Tenant API key |
| POST | `/generate` | Simulate a billable generation request and record usage | Tenant API key and idempotency key |
| GET | `/usage` | Retrieve the tenant monthly usage and cost summary | Tenant API key |
| POST | `/billing/checkout` | Create a Stripe Checkout session | Tenant API key and idempotency key |
| GET | `/billing/subscription` | Retrieve the tenant subscription | Tenant API key |
| POST | `/webhooks/stripe` | Receive and verify Stripe webhook events | Stripe signature |

### 10.1 Authentication

Tenant-protected endpoints use HTTP Bearer authentication. Replace the placeholder below with the API key generated for your own tenant:

```text
Authorization: Bearer <YOUR_TENANT_API_KEY>
```

### 10.2 Idempotency

Billable requests use the `Idempotency-Key` header. Reusing the same key for the same request prevents duplicate usage recording. Reusing a key with a different request payload results in a conflict.

Example headers:

```text
Authorization: Bearer <YOUR_TENANT_API_KEY>
Idempotency-Key: <UNIQUE_REQUEST_KEY>
```

### 10.3 Quota enforcement

Usage is checked against the authenticated tenant subscription plan. Requests that exceed the configured monthly API-call or AI-token quota return HTTP 429 with quota details. A tenant whose latest Pro subscription is past_due, unpaid or canceled receives HTTP 402 Payment Required. Tenants without a subscription continue on the Free plan.

### 10.4 Usage reporting

`GET /usage` returns the authenticated tenant usage summary for the current UTC calendar month, including API calls, AI tokens, configured limits and recorded costs.

## 11. Usage Cost Calculation

FlyRank stores monetary values as integers in micro-USD to avoid floating-point rounding errors.

AI token costs are calculated using configured token-category rates. The calculation distinguishes:

- Uncached input tokens.
- Cached input tokens.
- Output tokens.

Reasoning tokens are tracked as a subset of output tokens and are not counted twice in the token quota or cost calculation.

API usage costs and AI token costs are stored separately and combined to produce the total recorded usage cost.

The monthly usage report uses the current UTC calendar month. Its reporting period is independent of the Stripe subscription billing cycle.

## 12. Security

- Tenant API keys are stored as SHA-256 hashes rather than plaintext.
- Tenant-owned usage data is queried using tenant identifiers.
- Database constraints enforce important usage-event rules.
- Idempotency keys prevent duplicate billable usage events.
- Stripe webhook signatures are verified before events are accepted.
- Duplicate Stripe events are protected against using unique event identifiers.
- Environment secrets are loaded from `.env` and must not be committed.
- Stripe integration is intended for test mode only.

## 13. Background Processing and Reliability

Stripe events are handled through a database-backed background job system.

The worker supports job locking, recovery of stale jobs, retry attempts and exponential backoff. Jobs that permanently fail are logged for investigation.

Permanent-failure alerts are written as structured JSON records to application logs. External email, SMS and monitoring integrations are outside the current scope.

## 14. Current Scope and Limitations

- AI generation is simulated; no live language model provider is required.
- Stripe integration uses test mode and does not process real payments.
- The system does not implement invoices, proration or overage billing.
- Background failure alerts use structured application logs; external notification delivery is not implemented.
- Monthly usage reporting follows UTC calendar months rather than Stripe subscription billing periods.

## 15. Project Structure

```text
flyrank/
|-- app/
|   |-- api/
|   |-- core/
|   |-- db/
|   |-- models/
|   |-- repositories/
|   |-- schemas/
|   |-- services/
|   |-- workers/
|   |-- main.py
|-- migrations/
|-- scripts/
|-- tests/
|-- .env.example
|-- .gitignore
|-- alembic.ini
|-- compose.yaml
|-- requirements.txt
|-- pyproject.toml
|-- pytest.ini
|-- README.md
|-- DESIGN.md
|-- EVIDENCE.md
|-- BUILDLOG.md
|-- capstone.yaml
```

## 16. Project Documentation

- `DESIGN.md` – architecture, database design and engineering decisions.
- `EVIDENCE.md` – verification evidence for the capstone acceptance criteria.
- `BUILDLOG.md` – development history and AI assistance disclosure.
- `capstone.yaml` – project execution and endpoint metadata.

### 11.1 Configured Pricing Rates

The current project configuration uses the following illustrative rates:

| Category | Rate per million tokens |
|---|---:|
| Uncached input | $0.10 |
| Cached input | $0.01 |
| Output | $0.50 |

API metering is configured at $0.001 per API call.

These are project-configured demonstration rates, not a claim of current official provider pricing. The values are defined in `app/services/cost_service.py` and can be changed through the `TokenPricing` configuration.
