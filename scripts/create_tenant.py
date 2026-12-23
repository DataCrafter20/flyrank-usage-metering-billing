import argparse

from app.db.session import SessionLocal
from app.services.tenant_service import TenantService


def main():
    parser = argparse.ArgumentParser(
        description="Create a FlyRank tenant and generate its API key."
    )
    parser.add_argument(
        "name",
        help="Name of the tenant to create.",
    )
    args = parser.parse_args()

    with SessionLocal() as db:
        tenant, api_key = TenantService.create_tenant(
            db=db,
            name=args.name,
        )

    print("\nTenant created successfully.")
    print(f"Tenant ID: {tenant.id}")
    print(f"Tenant name: {tenant.name}")
    print("\nIMPORTANT: Copy this API key now. It will not be shown again.")
    print(f"API key: {api_key}")


if __name__ == "__main__":
    main()
