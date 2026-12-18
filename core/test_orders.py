import pytest
from django.contrib.auth.models import User
from django.core.management import call_command
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db


@pytest.fixture
def api():
    call_command("seed")
    c = APIClient()
    c.force_login(User.objects.get(username="demo"))
    return c


def test_dashboard(api):
    assert api.get("/").status_code == 200
    api.logout()
    assert api.get("/").status_code == 302


def test_token(api):
    api.logout()
    r = api.post("/api/token/", dict(username="demo", password="demo-local"))
    assert r.status_code == 200
    api.credentials(HTTP_AUTHORIZATION="Bearer " + r.data["access"])
    assert api.get(ENDPOINT).status_code == 200


def test_private():
    assert APIClient().get(ENDPOINT).status_code == 401


import hmac
import json
from concurrent.futures import ThreadPoolExecutor

from django.db import connections
from django.utils.timezone import now
from rest_framework.exceptions import ValidationError

from .models import Order, Product, Stock, Warehouse
from .services import reserve, transition
from .tasks import invoice, maintain

ENDPOINT = "/api/orders/"


@pytest.fixture
def held(api):
    return Order.objects.get(state="held")


def test_webhook(api, held, settings):
    settings.PAYMENT_SECRET = "test"
    raw = json.dumps(
        dict(order=str(held.pk), reference="txn1", amount=held.total)
    ).encode()
    sig = hmac.digest(b"test", raw, "sha256").hex()
    api.logout()
    for key, status in [("bad", 403), (sig, 200), (sig, 200)]:
        assert (
            api.post(
                "/api/payments/",
                raw,
                content_type="application/json",
                HTTP_X_SIGNATURE=key,
            ).status_code
            == status
        )
    assert held.events.filter(action="paid").count() == 1


def test_refund(held):
    before = held.stock.available
    transition(held.pk, "paid", amount=held.total)
    transition(held.pk, "refunded")
    with pytest.raises(ValidationError):
        transition(held.pk, "refunded")
    held.stock.refresh_from_db()
    assert held.stock.available == before + held.quantity


def test_expire(held):
    held.expires = now()
    held.save()
    with pytest.raises(ValidationError):
        transition(held.id, "paid", amount=held.total)
    maintain()
    maintain()
    held.refresh_from_db()
    assert held.state == "expired" and held.events.count() == 2


def test_permissions(api, held):
    api.force_login(User.objects.create(username="another"))
    assert api.get(ENDPOINT).data == []
    assert api.post(f"{ENDPOINT}{held.id}/settle/").status_code == 403


def test_pdf(api, held):
    transition(held.pk, "paid", amount=held.total)
    invoice(str(held.pk))
    assert api.get(f"{ENDPOINT}{held.pk}/receipt/").content.startswith(b"%PDF")


@pytest.mark.parametrize("qty", [0, -2, 99999])
def test_invalid(api, held, qty):
    assert (
        api.post(ENDPOINT, dict(stock_id=held.stock_id, quantity=qty)).status_code
        == 400
    )


@pytest.mark.django_db(transaction=True)
def test_no_oversell():
    u = User.objects.create(username="buyer")
    stock = Stock.objects.create(
        product=Product.objects.create(name="Tea", sku="A", price=50),
        warehouse=Warehouse.objects.create(name="Central"),
        available=10,
    )

    def attempt(_):
        try:
            reserve(u, stock.id, 1)
            return 1
        except ValidationError:
            return 0
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=16) as pool:
        assert sum(pool.map(attempt, range(100))) == 10
    stock.refresh_from_db()
    assert stock.available == 0 and Order.objects.count() == 10
