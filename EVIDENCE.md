# FlyRank – Verification and Evidence

## 1. Purpose

This document records the verification performed for the FlyRank Usage Metering and Billing Engine capstone. It distinguishes automated test results from manual integration checks.

## 2. Automated Test Results

**Verification date:** 23 December 2026

**Command executed:**

```powershell
python -m pytest -q
```

**Result:** 66 passed, 0 failed, 1 warning.

The test suite includes the following areas. The usage metering integration tests now also verify that past-due, unpaid and canceled Pro subscriptions return HTTP 402 without creating usage events, and that an active Pro subscription can still generate successfully.

| Test module | Area covered |
|---|---|
| `tests/integration/test_billing.py` | Billing and subscription API behaviour |
| `tests/integration/test_tenant_authentication.py` | Tenant authentication |
| `tests/integration/test_usage_metering.py` | Usage metering and request handling |
| `tests/integration/test_webhooks.py` | Stripe webhook processing |
| `tests/unit/test_cost_service.py` | Token and usage cost calculations |
| `tests/unit/test_security.py` | Security utility functions |
| `tests/unit/test_worker_service.py` | Background job processing and reliability |

### Test warning

One non-blocking `StarletteDeprecationWarning` was reported. It concerns the use of `httpx` with `starlette.testclient`. The tests completed successfully despite this warning. The dependency warning should be reviewed during future maintenance.

## 3. Code Quality

**Command executed:**

```powershell
ruff check .
```

**Result:** All checks passed!

## 4. Stripe Test-Mode Integration

A manual Stripe test-mode Checkout flow was completed successfully on 22 December 2026.

The verified integration steps were:

1. A Checkout session was initiated through the FlyRank billing API.
2. Stripe test mode completed the Checkout flow.
3. Stripe CLI forwarded the resulting webhook events to the local FastAPI application.
4. The webhook endpoint returned HTTP 200.
5. The subscription record was checked in PostgreSQL.
6. The tenant subscription was synchronised to the Pro plan with active status.

The database verification showed a Pro subscription with an active status and a subscription period from 22 December 2026 to 22 January 2027 (UTC).

No live payment was processed. This verification used Stripe test mode.

## 5. Acceptance-Criteria Verification

| Requirement | Verification evidence |
|---|---|
| Tenant authentication and isolation | Tenant authentication and usage integration tests |
| Usage metering | Usage metering integration tests, including no usage event creation for payment-required requests |
| Idempotent request handling | Usage metering integration tests |
| Quota and payment enforcement | Usage metering integration tests; quota exhaustion returns HTTP 429, while past-due, unpaid or canceled Pro subscriptions return HTTP 402 |
| Token cost calculation | Cost service unit tests |
| Cached input and output token pricing | Cost service unit tests and configured pricing values |
| Stripe Checkout | Successful manual Stripe test-mode Checkout flow |
| Webhook signature verification and event handling | Webhook integration tests and successful Stripe CLI forwarding |
| Subscription synchronisation | PostgreSQL verification after the Stripe test Checkout flow |
| Background job retries and reliability | Worker service unit tests |
| Database schema and migrations | Application database and migration setup |

## 6. Configured Demonstration Pricing

The current project configuration uses integer-based micro-USD calculations.

| Category | Configured rate per million tokens |
|---|---:|
| Uncached input | $0.10 |
| Cached input | $0.01 |
| Output | $0.50 |

The configured API metering charge is $0.001 per API call.

These are illustrative project configuration values, not a claim of official provider pricing. The configuration is defined in `app/services/cost_service.py`.

## 7. Background Processing and Failure Handling

The worker implementation includes retry handling, exponential backoff, stale-job recovery and a maximum attempt limit.

Permanent job failures produce application log alerts. No external email, SMS or monitoring notification service has been integrated.

## 8. Known Scope Limitations

- AI generation is simulated; no live AI provider is required.
- Stripe integration is configured for test mode.
- Invoice generation, proration and overage billing are outside the current scope.
- Usage reporting uses the UTC calendar month and is independent of the Stripe subscription billing period.
- The worker unit test verifies structured permanent-failure alert fields, including job ID, job type, tenant ID when available, attempt count, error and timestamp. External notification delivery is not implemented.

## 9. Evidence to Include in the Final Submission

Capture and retain screenshots or other permitted evidence showing:

- The successful automated test summary.
- The successful Ruff check.
- The Stripe test-mode Checkout completion.
- Stripe CLI webhook forwarding and the successful local response.
- The resulting active Pro subscription in the database, with sensitive identifiers excluded.
- Relevant API responses demonstrating usage, quota enforcement and tenant isolation.

Never include API keys, Stripe secret keys, webhook signing secrets, database passwords or other credentials in screenshots or submitted evidence.

## 10. Reproduction Commands

Run these commands from the project root with the virtual environment activated:

```powershell
python -m pytest -q
ruff check .
```

The Stripe integration check additionally requires PostgreSQL, the FastAPI application, Stripe test-mode configuration and Stripe CLI.
