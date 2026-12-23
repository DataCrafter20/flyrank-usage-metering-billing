from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import Plan

PLANS = [
    {
        "name": "Free",
        "monthly_api_limit": 1_000,
        "monthly_token_limit": 100_000,
        "price_cents": 0,
        "currency": "usd",
        "is_active": True,
    },
    {
        "name": "Pro",
        "monthly_api_limit": 10_000,
        "monthly_token_limit": 1_000_000,
        "price_cents": 1_900,
        "currency": "usd",
        "is_active": True,
    },
]


def seed_plans():
    with SessionLocal() as db:
        try:
            for plan_data in PLANS:
                plan = db.scalar(
                    select(Plan).where(Plan.name == plan_data["name"])
                )

                if plan is None:
                    plan = Plan(**plan_data)
                    db.add(plan)
                    print(f"Created plan: {plan_data['name']}")
                else:
                    for field, value in plan_data.items():
                        setattr(plan, field, value)
                    print(f"Updated plan: {plan_data['name']}")

            db.commit()
            print("\nPlan seeding completed successfully.")

        except Exception:
            db.rollback()
            raise


if __name__ == "__main__":
    seed_plans()
