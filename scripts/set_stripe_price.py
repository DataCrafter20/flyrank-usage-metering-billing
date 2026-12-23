import sys

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import Plan


def set_stripe_price_id(price_id: str) -> None:
    if not price_id.startswith("price_"):
        raise ValueError(
            "The Stripe Price ID should start with 'price_'."
        )

    with SessionLocal() as db:
        try:
            pro_plan = db.scalar(
                select(Plan).where(Plan.name == "Pro")
            )

            if pro_plan is None:
                raise RuntimeError(
                    "The Pro plan does not exist. Run python -m scripts.seed_plans first."
                )

            pro_plan.stripe_price_id = price_id
            db.commit()

            print("Stripe Price ID saved to the Pro plan.")
        except Exception:
            db.rollback()
            raise


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(
            "Usage: python -m scripts.set_stripe_price price_XXXXXXXX"
        )
        raise SystemExit(1)

    try:
        set_stripe_price_id(sys.argv[1])
    except Exception as error:
        print(f"Could not configure Stripe Price ID: {error}")
        raise SystemExit(1) from error
