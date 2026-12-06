import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_store_settings(client: AsyncClient, admin_auth, customer_auth):
    _, admin_headers = admin_auth
    _, customer_headers = customer_auth

    # 1. Public can read store settings
    res = await client.get("/settings")
    assert res.status_code == 200
    data = res.json()["data"]
    assert "brand_name" in data

    # 2. Customer cannot update settings (403)
    res_cust = await client.put(
        "/settings",
        json={"brand_name": "Hacked Store"},
        headers=customer_headers,
    )
    assert res_cust.status_code == 403

    # 3. Admin can update store settings
    res_admin = await client.put(
        "/settings",
        json={
            "brand_name": "STREETWEAR CO",
            "logo_url": "https://example.com/logo.png",
            "delivery_charge": 75.0,
        },
        headers=admin_headers,
    )
    assert res_admin.status_code == 200
    assert res_admin.json()["data"]["brand_name"] == "STREETWEAR CO"
    assert res_admin.json()["data"]["delivery_charge"] == 75.0


@pytest.mark.asyncio
async def test_coupons_and_checkout_discount(client: AsyncClient, admin_auth, customer_auth):
    _, admin_headers = admin_auth
    _, customer_headers = customer_auth

    # 1. Admin creates Category & Product
    cat_res = await client.post(
        "/admin/categories",
        json={"name": "Apparel", "slug": "apparel"},
        headers=admin_headers,
    )
    cat_pid = cat_res.json()["data"]["public_id"]

    prod_res = await client.post(
        "/admin/products",
        json={
            "name": "Hoodie",
            "slug": "street-hoodie",
            "price": 100.0,
            "stock_qty": 20,
            "images": ["https://example.com/hoodie.jpg"],
            "category_public_id": cat_pid,
        },
        headers=admin_headers,
    )
    prod_pid = prod_res.json()["data"]["public_id"]

    # 2. Admin creates a 20% coupon
    coupon_res = await client.post(
        "/admin/coupons",
        json={
            "code": "SAVE20",
            "discount_type": "percentage",
            "discount_value": 20.0,
            "min_order_amount": 50.0,
            "max_discount_amount": 50.0,
        },
        headers=admin_headers,
    )
    assert coupon_res.status_code == 201
    assert coupon_res.json()["data"]["code"] == "SAVE20"

    # 3. Customer validates coupon with subtotal 100 -> discount 20
    val_res = await client.post(
        "/coupons/validate",
        json={"code": "save20", "subtotal": 100.0},
    )
    assert val_res.status_code == 200
    val_data = val_res.json()["data"]
    assert val_data["valid"] is True
    assert val_data["discount_amount"] == 20.0
    assert val_data["new_subtotal"] == 80.0

    # 4. Customer adds product to cart and checks out with coupon
    await client.post(
        "/cart/items",
        json={"product_public_id": prod_pid, "quantity": 1},
        headers=customer_headers,
    )

    checkout_res = await client.post(
        "/checkout",
        json={
            "address": {
                "full_name": "John Doe",
                "phone": "+1234567890",
                "address_line": "123 Main St",
                "city": "Metropolis",
                "district": "Central",
            },
            "payment_method": "cod",
            "coupon_code": "SAVE20",
        },
        headers=customer_headers,
    )
    assert checkout_res.status_code == 201
    order_data = checkout_res.json()["data"]
    assert order_data["subtotal"] == 100.0
    assert order_data["discount"] == 20.0
    assert order_data["total"] == 130.0  # 100 - 20 + 50 delivery
    assert order_data["coupon_code"] == "SAVE20"

    # 5. Public Order Tracking
    track_res = await client.get(
        f"/orders/track?order_number={order_data['order_number']}&phone=1234567890"
    )
    assert track_res.status_code == 200
    assert track_res.json()["data"]["order_number"] == order_data["order_number"]


@pytest.mark.asyncio
async def test_product_reviews(client: AsyncClient, admin_auth, customer_auth):
    _, admin_headers = admin_auth
    _, customer_headers = customer_auth

    # 1. Admin creates Category & Product
    cat_res = await client.post(
        "/admin/categories",
        json={"name": "Accessories", "slug": "accessories"},
        headers=admin_headers,
    )
    cat_pid = cat_res.json()["data"]["public_id"]

    prod_res = await client.post(
        "/admin/products",
        json={
            "name": "Leather Cap",
            "slug": "leather-cap",
            "price": 35.0,
            "stock_qty": 10,
            "images": ["https://example.com/cap.jpg"],
            "category_public_id": cat_pid,
        },
        headers=admin_headers,
    )
    prod_pid = prod_res.json()["data"]["public_id"]

    # 2. Check initial reviews
    rev_res = await client.get(f"/products/{prod_pid}/reviews")
    assert rev_res.status_code == 200
    assert rev_res.json()["data"]["total_reviews"] == 0
    assert rev_res.json()["data"]["avg_rating"] == 0.0

    # 3. Customer posts a review
    post_rev = await client.post(
        f"/products/{prod_pid}/reviews",
        json={
            "rating": 5,
            "title": "Incredible Quality!",
            "comment": "Best leather cap I have ever owned. Fits perfectly.",
        },
        headers=customer_headers,
    )
    assert post_rev.status_code == 201
    assert post_rev.json()["data"]["rating"] == 5

    # 4. Check reviews summary again
    summary_res = await client.get(f"/products/{prod_pid}/reviews")
    assert summary_res.status_code == 200
    summary = summary_res.json()["data"]
    assert summary["total_reviews"] == 1
    assert summary["avg_rating"] == 5.0
    assert len(summary["reviews"]) == 1
    assert summary["reviews"][0]["title"] == "Incredible Quality!"


@pytest.mark.asyncio
async def test_media_upload_requires_admin(client: AsyncClient, admin_auth, customer_auth, tmp_path, monkeypatch):
    from src.config import settings
    monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "VERCEL_BLOB_TOKEN", None)

    _, admin_headers = admin_auth
    _, customer_headers = customer_auth

    files = {"file": ("test.png", b"\x89PNG\r\n\x1a\nfake", "image/png")}

    # Anonymous rejected
    anon_res = await client.post("/media/upload", files=files)
    assert anon_res.status_code in (401, 403)

    # Customer rejected
    cust_res = await client.post("/media/upload", files=files, headers=customer_headers)
    assert cust_res.status_code == 403

    # Admin succeeds
    admin_res = await client.post("/media/upload", files=files, headers=admin_headers)
    assert admin_res.status_code == 201
    assert "/uploads/media/" in admin_res.json()["data"]["url"]


@pytest.mark.asyncio
async def test_google_login_and_stripe_and_email(client: AsyncClient, admin_auth, monkeypatch):
    from src.auth import services as auth_services
    from src.orders import tasks as order_tasks

    async def fake_verify(id_token: str):
        assert id_token == "valid-google-id-token"
        return {
            "sub": "google-uid-123",
            "email": "googleuser@example.com",
            "name": "Google Shopper",
            "picture": "https://example.com/avatar.png",
        }

    monkeypatch.setattr(auth_services, "verify_google_id_token", fake_verify)

    # 1. Google login creates customer & issues JWT
    g_res = await client.post("/auth/google", json={"id_token": "valid-google-id-token"})
    assert g_res.status_code == 200
    token = g_res.json()["data"]["access_token"]
    g_headers = {"Authorization": f"Bearer {token}"}

    me_res = await client.get("/auth/me", headers=g_headers)
    assert me_res.status_code == 200
    assert me_res.json()["data"]["email"] == "googleuser@example.com"

    # 2. Stripe session returns clear 400 when not configured
    _, admin_headers = admin_auth
    cat_pid = (await client.post("/admin/categories", json={"name": "Shoes"}, headers=admin_headers)).json()["data"]["public_id"]
    prod_pid = (
        await client.post(
            "/admin/products",
            json={
                "name": "Sneakers",
                "price": 80.0,
                "stock_qty": 5,
                "category_public_id": cat_pid,
            },
            headers=admin_headers,
        )
    ).json()["data"]["public_id"]

    await client.post("/cart/items", json={"product_public_id": prod_pid, "quantity": 1}, headers=g_headers)
    order_res = await client.post(
        "/checkout",
        json={
            "address": {
                "full_name": "Google Shopper",
                "phone": "01711112222",
                "address_line": "Road 1",
                "city": "Dhaka",
                "district": "Dhaka",
            },
            "payment_method": "stripe",
        },
        headers=g_headers,
    )
    assert order_res.status_code == 201
    order_pid = order_res.json()["data"]["public_id"]

    stripe_res = await client.post(f"/orders/me/{order_pid}/stripe-session", headers=g_headers)
    assert stripe_res.status_code == 400
    assert stripe_res.json()["code"] == "STRIPE_NOT_CONFIGURED"

    # 3. Email task falls back to logging cleanly when SMTP is unconfigured, and sends via SMTP when configured
    log_result = order_tasks.send_order_confirmation_email("ORD-1", "googleuser@example.com", 130.0)
    assert log_result["status"] == "logged"

    sent_calls = []
    monkeypatch.setattr(order_tasks.settings, "SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(order_tasks.settings, "SMTP_FROM_EMAIL", "noreply@example.com")
    monkeypatch.setattr(order_tasks, "_send_smtp_email", lambda to, sub, body: sent_calls.append((to, sub, body)))

    smtp_result = order_tasks.send_order_confirmation_email("ORD-2", "googleuser@example.com", 130.0)
    assert smtp_result["status"] == "sent"
    assert len(sent_calls) == 1


def test_normalize_aiven_database_url():
    from src.database import normalize_database_url

    url, connect_args = normalize_database_url(
        "postgres://avnadmin:pass@pg-demo.aivencloud.com:12345/defaultdb?sslmode=require"
    )
    assert url == "postgresql+asyncpg://avnadmin:pass@pg-demo.aivencloud.com:12345/defaultdb"
    assert connect_args == {"ssl": "require"}



