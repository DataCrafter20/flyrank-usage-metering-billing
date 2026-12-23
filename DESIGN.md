# FlyRank - Technical Design

## 1. Project Overview

FlyRank is a multi-tenant usage metering and billing engine built with Python and FastAPI.

The system allows tenants to perform billable API operations while tracking usage, calculating costs, enforcing subscription quotas, and managing subscription status through Stripe test mode.

The application uses PostgreSQL for persistent storage, SQLAlchemy for database access, and Alembic for database migrations.

## 2. Project Goals

The main engineering goals are:

- Track API calls and simulated AI token usage.
- Ensure usage events are recorded idempotently.
- Isolate usage and billing data between tenants.
- Support Free and Pro subscription plans.
- Enforce monthly usage quotas.
- Calculate usage costs using integer-based monetary values.
- Integrate Stripe Checkout in test mode.
- Verify and deduplicate Stripe webhook events.
- Process background jobs with retries and failure logging.
- Provide automated tests and documentation for verification.


## 3. High-Level Architecture

FlyRank uses a layered backend architecture that separates HTTP request handling, business logic, database access, and background processing.

The main components are:

- **API layer:** FastAPI routes handle incoming HTTP requests.
- **Authentication layer:** Identifies tenants using API keys.
- **Service layer:** Handles metering, idempotency, quota enforcement, cost calculations, and billing operations.
- **Data layer:** SQLAlchemy models and database operations persist application data in PostgreSQL.
- **Background worker:** Processes queued jobs, including Stripe event processing and retry handling.

### Architecture Diagram

```text
                 Client
                   |
                   v
             FastAPI Application
                   |
          +--------+--------+
          |        |        |
       Usage    Billing  Webhooks
          |        |        |
          +--------+--------+
                   |
             Service Layer
                   |
             SQLAlchemy ORM
                   |
                   v
              PostgreSQL

          Background Worker
                   |
          Background Job Queue
```

The background worker runs independently of the API request lifecycle. It retrieves pending jobs from PostgreSQL and processes them using retry and failure-handling rules.


## 4. Database Design

FlyRank uses PostgreSQL as its persistent relational database. SQLAlchemy models define the database entities, while Alembic manages schema migrations.

### 4.1 Main Database Entities

- **Tenant:** Stores tenant identity, name, API key hash, and account status.
- **Plan:** Stores subscription plan names, monthly usage quotas, prices, currency, and optional Stripe Price IDs.
- **Subscription:** Links a tenant to a plan and stores Stripe customer and subscription identifiers, subscription status, and billing period information.
- **UsageEvent:** Records billable usage, idempotency information, token counts, and calculated costs.
- **StripeEvent:** Stores Stripe event identifiers, event types, payloads, processing status, attempts, and error information.
- **BackgroundJob:** Stores queued work, job payloads, processing status, retry counts, scheduling information, and errors.

### 4.2 Relationships and Constraints

A tenant can have subscription records and usage events. Each subscription references a plan. Database foreign keys enforce these relationships.

Unique constraints prevent duplicate tenant API keys and duplicate Stripe identifiers where applicable. Check constraints validate important usage and subscription values.

Indexes support common queries, including tenant usage history, subscription status, Stripe event processing status, and background job scheduling.

### 4.3 Tenant Isolation

Each authenticated request identifies its tenant through an API key. The application stores a SHA-256 hash of the API key rather than the original key.

Usage records are associated with a tenant, and usage queries and quota calculations are scoped to the authenticated tenant. The database also enforces uniqueness of idempotency keys within each tenant.

This prevents one tenant from using another tenant's idempotency key or accessing another tenant's usage through the normal application request flow.


## 5. Usage Metering and Idempotency

FlyRank records two billable usage types:

- API calls.
- AI token usage.

The POST /generate endpoint simulates an AI generation request and records the associated usage.

### 5.1 Idempotency

Billable requests require an Idempotency-Key header. The application associates each usage event with the authenticated tenant and the supplied idempotency key.

A database unique constraint on the combination of tenant ID and idempotency key prevents duplicate usage events for the same tenant.

The request hash is used to distinguish a retry of the original request from reuse of the same key with different request data. A conflicting reuse returns HTTP 409.

This design protects usage records against accidental duplicate billing when clients retry requests.

### 5.2 Quota Enforcement

The application calculates the tenant's usage for the current billing period and compares it with the quota of the applicable subscription plan.

The system supports Free and Pro plans. Requests that exceed an applicable monthly API-call or token quota are rejected with HTTP 429 and quota-related information. When the tenant's latest Pro subscription is past_due, unpaid or canceled, the API rejects new billable requests with HTTP 402 Payment Required. Tenants without a subscription retain the Free plan. Active and trialing Pro subscriptions use the Pro plan.

### 5.3 Subscription Plans

| Plan | Monthly API Calls | Monthly Tokens | Monthly Price |
|---|---:|---:|---:|
| Free | 1,000 | 100,000 | $0.00 |
| Pro | 10,000 | 1,000,000 | $19.00 |

The plan definitions are seeded into the database through scripts/seed_plans.py.




## 6. Usage Cost Calculation

FlyRank calculates usage costs using fixed, integer-based pricing rates. Costs are stored in micro-USD to avoid floating-point rounding errors.

### 6.1 Token Categories

The cost calculation distinguishes between:

- Uncached input tokens.
- Cached input tokens.
- Output tokens.
- API calls.

Cached input tokens are treated as a subset of total input tokens. Reasoning tokens are treated as a subset of output tokens. These subsets are not counted twice.

### 6.2 Configured Pricing Rates

The implementation uses the following configured rates:

| Usage Category | Rate |
|---|---:|
| Uncached input tokens | $0.10 per million tokens |
| Cached input tokens | $0.01 per million tokens |
| Output tokens | $0.50 per million tokens |
| API calls | $0.001 per call |

These are pinned project pricing assumptions, not dynamically retrieved provider prices.

### 6.3 Calculation Method

Token costs are calculated using integer micro-USD rates. The calculation separates cached and uncached input tokens and calculates output token costs independently.

The API call cost is added to the token cost to determine the total usage cost.

The implementation rounds calculated costs up to the next micro-USD unit where necessary.

### 6.4 Validation

Database constraints and application validation enforce non-negative cost values and valid token relationships. Cached input tokens cannot exceed total input tokens, and reasoning tokens cannot exceed output tokens.


### 6.5 Monthly Usage and Cost Rollups

The GET /usage endpoint provides a usage summary for the authenticated tenant and the current UTC calendar month. The reporting period starts at 00:00 UTC on the first day of the month and ends at 00:00 UTC on the first day of the following month. This period is independent of the Stripe subscription billing cycle.

The summary includes API call usage, token usage, and the calculated monetary cost. Costs are aggregated from the tenant's recorded usage events using the configured pricing rates.

Each tenant's usage is calculated independently so that one tenant's activity is not included in another tenant's totals.

## 7. Stripe Integration

FlyRank integrates with Stripe Checkout in test mode to support Pro plan subscription activation. The application does not process real payments.

### 7.1 Checkout Flow

An authenticated tenant sends a request to POST /billing/checkout with an Idempotency-Key header.

The backend creates a Stripe Checkout Session using the configured Pro Stripe Price ID and returns the Checkout URL.

The application prevents a tenant with an active subscription from creating another Checkout Session.

### 7.2 Webhook Signature Verification

Stripe sends webhook events to POST /webhooks/stripe.

The endpoint verifies the Stripe-Signature header against the raw request body using the configured webhook signing secret.

Requests with invalid signatures are rejected.

Supported events include checkout.session.completed, customer.subscription.updated, and customer.subscription.deleted.

### 7.3 Event Deduplication and Processing

Stripe event IDs are stored with a database uniqueness constraint to prevent duplicate event processing.

Accepted events are recorded and queued for background processing. The worker processes the queued events and synchronizes subscription information with the application database.

Unsupported event types are acknowledged without applying subscription changes.


## 8. Background Jobs and Reliability

FlyRank uses a separate background worker process to handle queued Stripe event processing.

### 8.1 Job Processing

The worker can be started with:

```powershell
python -m app.workers.run_worker
```

The worker polls for available jobs every five seconds by default. It can also process a single job using the --once option.

### 8.2 Safe Job Claiming

The worker uses PostgreSQL row locking with SELECT FOR UPDATE SKIP LOCKED to prevent multiple workers from claiming the same job simultaneously.

A job lease timeout allows abandoned jobs to be recovered if a worker stops while processing a job.

### 8.3 Retries and Backoff

Jobs can be attempted up to five times. Failed jobs are rescheduled using exponential backoff, starting at 30 seconds and capped at one hour.

The worker tracks attempt counts, retry scheduling, processing status, and error information.

### 8.4 Permanent Failure Handling

When a job exhausts its retry attempts, it is marked as permanently failed and an alert is written to the application logs.

Permanent-failure alerts are emitted as structured JSON application logs containing the alert type, job ID, job type, tenant ID when available, attempt count, maximum attempts, error message and timestamp. External email and SMS notifications are outside the current scope.


## 9. API Design

FlyRank exposes REST endpoints through FastAPI. Tenant-specific endpoints require API key authentication, while Stripe webhooks use signature verification.

### 9.1 Endpoint Summary

| Method | Endpoint | Purpose |
|---|---|---|
| GET | /health | Check API and database health. |
| GET | /tenants/me | Retrieve the authenticated tenant. |
| POST | /generate | Simulate generation and record billable usage. |
| GET | /usage | Retrieve the authenticated tenant's usage summary. |
| POST | /billing/checkout | Create a Stripe test-mode Checkout Session. |
| GET | /billing/subscription | Retrieve the tenant's subscription information. |
| POST | /webhooks/stripe | Receive and verify Stripe webhook events. |

### 9.2 Authentication

Tenant API requests use an API key supplied in the request headers. The application hashes API keys before storing them and uses the authenticated tenant context to scope data access.

The health endpoint is public. The Stripe webhook endpoint does not use tenant API key authentication; it verifies Stripe's signature instead.

### 9.3 Important Response Codes

- HTTP 200: Request completed successfully.
- HTTP 400: Invalid webhook signature or malformed request, where applicable.
- HTTP 409: Idempotency key conflict or an incompatible existing billing state.
- HTTP 402: Payment required for a past-due, unpaid or canceled latest Pro subscription.
- HTTP 429: Usage quota exceeded.
- HTTP 502 or 503: Relevant external billing provider or configuration failure.

The API uses structured error responses to communicate failures to clients.


## 10. Security and Configuration

### 10.1 Tenant Data Protection

Each tenant authenticates using an API key. The application stores a SHA-256 hash instead of the original API key.

Usage queries and quota calculations are scoped to the authenticated tenant.

Database constraints provide additional protection for data integrity, including tenant-scoped idempotency.

### 10.2 Environment Configuration

Sensitive configuration is supplied through environment variables and the local .env file.

The .env file is excluded from Git through .gitignore. The repository provides a .env.example file containing safe placeholder values.

Stripe credentials must use test-mode values during development and capstone verification.

### 10.3 Database Migrations

FlyRank uses Alembic to manage database schema changes. Migrations provide a repeatable way to create and update the PostgreSQL schema.

Application-level validation and database constraints work together to protect data integrity.

## 11. Current Scope and Limitations

The current implementation focuses on the capstone requirements and intentionally keeps the billing workflow limited.

- AI generation is simulated; the application does not call a live language model.
- Stripe integration uses test mode only.
- Live payment processing is not supported.
- Invoicing, proration, tax calculation, refunds, and overage billing are outside the current scope.
- Permanent background job failures produce structured JSON application-log alerts; external alert delivery is not implemented.
- Token prices are fixed project configuration values and are not dynamically synchronized with provider pricing.

These limitations define the current implementation scope and are not claims of completed functionality.
