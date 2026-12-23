from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.core.security import hash_api_key
from app.db.dependencies import get_db
from app.main import app
from app.repositories.tenant_repository import TenantRepository


@pytest.fixture
def client():
    # The authentication tests do not need a real database session.
    app.dependency_overrides[get_db] = lambda: None

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


def make_tenant(tenant_id, name, is_active=True):
    return SimpleNamespace(
        id=tenant_id,
        name=name,
        is_active=is_active,
    )


def test_valid_api_key_returns_correct_tenant(client, monkeypatch):
    api_key = "flyrank_valid_customer_key"
    expected_tenant = make_tenant(
        "tenant-001",
        "Customer One",
    )

    def fake_lookup(db, api_key_hash):
        assert api_key_hash == hash_api_key(api_key)
        return expected_tenant

    monkeypatch.setattr(
        TenantRepository,
        "get_by_api_key_hash",
        staticmethod(fake_lookup),
    )

    response = client.get(
        "/tenants/me",
        headers={"Authorization": f"Bearer {api_key}"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "id": "tenant-001",
        "name": "Customer One",
        "is_active": True,
    }


def test_invalid_api_key_returns_401(client, monkeypatch):
    monkeypatch.setattr(
        TenantRepository,
        "get_by_api_key_hash",
        staticmethod(lambda db, api_key_hash: None),
    )

    response = client.get(
        "/tenants/me",
        headers={"Authorization": "Bearer invalid_key"},
    )

    assert response.status_code == 401


def test_missing_api_key_returns_401(client):
    response = client.get("/tenants/me")

    assert response.status_code == 401


def test_inactive_tenant_returns_401(client, monkeypatch):
    api_key = "flyrank_inactive_customer_key"

    inactive_tenant = make_tenant(
        "tenant-002",
        "Inactive Customer",
        is_active=False,
    )

    monkeypatch.setattr(
        TenantRepository,
        "get_by_api_key_hash",
        staticmethod(lambda db, api_key_hash: inactive_tenant),
    )

    response = client.get(
        "/tenants/me",
        headers={"Authorization": f"Bearer {api_key}"},
    )

    assert response.status_code == 401


def test_two_api_keys_resolve_to_different_tenants(client, monkeypatch):
    first_key = "flyrank_first_customer_key"
    second_key = "flyrank_second_customer_key"

    tenants_by_hash = {
        hash_api_key(first_key): make_tenant(
            "tenant-001",
            "First Customer",
        ),
        hash_api_key(second_key): make_tenant(
            "tenant-002",
            "Second Customer",
        ),
    }

    def fake_lookup(db, api_key_hash):
        return tenants_by_hash.get(api_key_hash)

    monkeypatch.setattr(
        TenantRepository,
        "get_by_api_key_hash",
        staticmethod(fake_lookup),
    )

    first_response = client.get(
        "/tenants/me",
        headers={"Authorization": f"Bearer {first_key}"},
    )

    second_response = client.get(
        "/tenants/me",
        headers={"Authorization": f"Bearer {second_key}"},
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 200

    assert first_response.json()["id"] == "tenant-001"
    assert second_response.json()["id"] == "tenant-002"

    assert first_response.json()["id"] != second_response.json()["id"]
