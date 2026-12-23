# FlyRank - Build Log

## 1. Project Information

- **Project:** FlyRank - Usage Metering and Billing Engine
- **Development period:** December 2026
- **Primary language:** Python 3.11
- **Framework:** FastAPI
- **Database:** PostgreSQL

## 2. Development Milestones

### Architecture and planning

- Reviewed the capstone requirements and identified the core acceptance criteria.
- Designed a layered backend architecture.
- Defined the database entities for tenants, plans, subscriptions, usage events, Stripe events and background jobs.
- Documented the architecture and engineering decisions in `DESIGN.md`.

### Backend implementation

- Implemented tenant authentication and API-key hashing.
- Implemented usage metering and idempotent request handling.
- Implemented monthly quota enforcement, returning HTTP 429 for exhausted quotas and HTTP 402 for past-due, unpaid or canceled latest Pro subscriptions.
- Implemented integer-based token and API usage cost calculations.
- Implemented Stripe test-mode Checkout and webhook processing.
- Implemented background job processing, retries and failure logging.
- Added database migrations and automated tests.

### Verification

- Completed the automated test suite after payment-status handling: 66 passed, 0 failed, with 1 deprecation warning.
- Ran Ruff successfully: all checks passed.
- Completed a manual Stripe test-mode Checkout flow.
- Verified webhook forwarding and subscription synchronisation in PostgreSQL.

## 3. Engineering Decisions

- Used integer-based micro-USD values to avoid floating-point monetary calculation errors.
- Used tenant-scoped database queries and unique idempotency constraints to protect usage records.
- Used Stripe signature verification and event deduplication for webhook processing.
- Used background jobs with retry handling and exponential backoff for asynchronous work.
- Kept AI generation simulated so the project can demonstrate metering without requiring a live AI provider.
- Used UTC calendar-month boundaries for usage reporting.

## 4. AI Assistance Disclosure

AI assistance was used during development for:

- Reviewing requirements and discussing backend architecture.
- Explaining database design, usage metering, idempotency and billing concepts.
- Providing implementation guidance and helping review code.
- Troubleshooting development and PowerShell command issues.
- Drafting and reviewing project documentation.
- Helping interpret test results and identify potential improvements.

The developer executed commands, inspected project files, ran automated tests, performed the Stripe test-mode integration checks and reviewed the resulting project behaviour.

AI-generated suggestions were treated as guidance and were checked against the actual project files and command output. For example, an initial documentation suggestion used an X-API-Key header, but inspection of the FastAPI HTTPBearer dependency showed that the correct interface is Authorization: Bearer; the README was corrected. A requirements review also identified the missing distinction between HTTP 402 payment-required responses and HTTP 429 quota responses; the implementation and integration tests were updated and verified. Test results and integration outcomes are recorded only where verification was performed.

## 5. Known Issues and Future Improvements

- Review the Starlette deprecation warning related to `httpx` and `starlette.testclient`.
- Implemented structured JSON application-log alerts for permanently failed background jobs. External notification integrations remain outside scope.
- Add further operational monitoring and production deployment configuration.
- Extend billing capabilities only if required by a future project scope.

## 6. Final Development Principle

The goal of this project is to demonstrate a maintainable, testable and secure backend system. Implementation decisions and verification results should remain understandable and reproducible by another developer.
