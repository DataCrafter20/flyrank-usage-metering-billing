import hashlib
import json
import math
from uuid import UUID

from sqlalchemy.orm import Session

from app.models import UsageEvent
from app.repositories.usage_repository import UsageRepository
from app.services.cost_service import CostService
from app.services.quota_service import QuotaService


class IdempotencyConflictError(Exception):
    pass


class MeteringService:

    @staticmethod
    def generate(
        db: Session,
        tenant_id: UUID,
        idempotency_key: str,
        prompt: str,
    ) -> dict:
        request_data = {"prompt": prompt}

        canonical_request = json.dumps(
            request_data,
            sort_keys=True,
            separators=(",", ":"),
        )

        request_hash = hashlib.sha256(
            canonical_request.encode("utf-8")
        ).hexdigest()

        try:
            tenant = UsageRepository.lock_tenant(db, tenant_id)

            if tenant is None or not tenant.is_active:
                raise ValueError("Tenant is unavailable.")

            existing_event = UsageRepository.get_by_idempotency_key(
                db,
                tenant_id,
                idempotency_key,
            )

            if existing_event is not None:
                if existing_event.request_hash != request_hash:
                    raise IdempotencyConflictError(
                        "This idempotency key was already used "
                        "with a different request."
                    )

                if existing_event.response_payload is None:
                    raise RuntimeError(
                        "The original usage event has no saved response."
                    )

                db.commit()
                return existing_event.response_payload

            # Simulated token usage for the dummy generation endpoint.
            input_tokens = max(1, math.ceil(len(prompt) / 4))
            output = f"FlyRank demo response for: {prompt}"
            output_tokens = max(1, math.ceil(len(output) / 4))

            cached_input_tokens = 0
            reasoning_tokens = 0
            total_tokens = input_tokens + output_tokens

            plan = QuotaService.check_generation_quota(
                db,
                tenant_id,
                total_tokens,
            )

            # Calculate API and AI token costs separately.
            cost = CostService().calculate(
                api_calls=1,
                input_tokens=input_tokens,
                cached_input_tokens=cached_input_tokens,
                output_tokens=output_tokens,
                reasoning_tokens=reasoning_tokens,
            )

            event = UsageEvent(
                tenant_id=tenant_id,
                usage_type="api_call",
                quantity=1,
                idempotency_key=idempotency_key,
                request_hash=request_hash,
                input_tokens=input_tokens,
                cached_input_tokens=cached_input_tokens,
                output_tokens=output_tokens,
                reasoning_tokens=reasoning_tokens,
                api_cost_microusd=cost.api_usage_cost_microusd,
                ai_token_cost_microusd=cost.ai_token_cost_microusd,
                cost_microusd=cost.total_cost_microusd,
            )

            UsageRepository.create(db, event)

            response_payload = {
                "event_id": str(event.id),
                "output": output,
                "plan": plan.name,
                "usage": {
                    "input_tokens": input_tokens,
                    "cached_input_tokens": cached_input_tokens,
                    "output_tokens": output_tokens,
                    "reasoning_tokens": reasoning_tokens,
                    "total_tokens": total_tokens,
                },
            }

            event.response_payload = response_payload

            db.commit()

            return response_payload

        except Exception:
            db.rollback()
            raise
