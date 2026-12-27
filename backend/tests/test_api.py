import uuid
import httpx
import pytest

BASE_URL = "http://127.0.0.1:8000/api/v1"


def register_and_login(client: httpx.Client, org_prefix: str):
    suffix = uuid.uuid4().hex[:6]
    slug = f"{org_prefix}-{suffix}"
    email = f"admin@{slug}.com"
    password = "Password123!"

    reg_res = client.post(
        "/auth/register-org",
        json={
            "org_name": f"{org_prefix.title()} {suffix}",
            "org_slug": slug,
            "email": email,
            "password": password,
            "full_name": f"{org_prefix.title()} Admin",
        },
    )
    assert reg_res.status_code in (200, 201), reg_res.text

    login_res = client.post(
        "/auth/login",
        json={"org_slug": slug, "email": email, "password": password},
    )
    assert login_res.status_code == 200, login_res.text
    data = login_res.json()
    return {
        "Authorization": f"Bearer {data['access_token']}",
        "X-CSRF-Token": data.get("csrf_token", ""),
    }


def test_rls_isolation_and_ticket_flow():
    with httpx.Client(base_url=BASE_URL, timeout=10.0) as client:
        # 1. Two separate tenants create & login
        tenant_a_headers = register_and_login(client, "alpha")
        tenant_b_headers = register_and_login(client, "beta")

        # 2. Tenant A creates a ticket
        create_res = client.post(
            "/tickets",
            headers=tenant_a_headers,
            json={
                "subject": "Payment gateway timeout",
                "description": "Checkout fails after 30s",
                "priority": "high",
            },
        )
        assert create_res.status_code == 201, create_res.text
        ticket = create_res.json()
        ticket_id = ticket["id"]

        # 3. Tenant A posts a message on its own ticket
        msg_res = client.post(
            f"/tickets/{ticket_id}/messages",
            headers=tenant_a_headers,
            json={"body": "Checking logs now", "is_internal": True},
        )
        assert msg_res.status_code == 201, msg_res.text

        # 4. Tenant A can read its messages & audit logs
        msgs = client.get(f"/tickets/{ticket_id}/messages", headers=tenant_a_headers)
        assert msgs.status_code == 200
        assert len(msgs.json()) == 1

        logs = client.get(f"/tickets/{ticket_id}/audit-logs", headers=tenant_a_headers)
        assert logs.status_code == 200
        actions = [l["action"] for l in logs.json()]
        assert "message_added" in actions

        # 5. Tenant B CANNOT see Tenant A's ticket, messages, or audit logs (RLS Check)
        assert client.get(f"/tickets/{ticket_id}", headers=tenant_b_headers).status_code == 404
        assert client.get(f"/tickets/{ticket_id}/messages", headers=tenant_b_headers).status_code == 404
        assert client.get(f"/tickets/{ticket_id}/audit-logs", headers=tenant_b_headers).status_code == 404


def test_ticket_creation_idempotency():
    with httpx.Client(base_url=BASE_URL, timeout=10.0) as client:
        headers = register_and_login(client, "idem")
        headers["Idempotency-Key"] = f"key-{uuid.uuid4().hex}"

        payload = {
            "subject": "Duplicate click test",
            "description": "Should only create one ticket",
            "priority": "medium",
        }

        res1 = client.post("/tickets", headers=headers, json=payload)
        res2 = client.post("/tickets", headers=headers, json=payload)

        assert res1.status_code == 201, res1.text
        assert res2.status_code == 201, res2.text
        assert res1.json()["id"] == res2.json()["id"]
