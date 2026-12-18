from datetime import timedelta

from django.db import transaction
from django.db.models import F
from django.shortcuts import get_object_or_404
from django.utils.timezone import now
from rest_framework.exceptions import ValidationError

from .models import Event, Order, Stock


@transaction.atomic
def reserve(buyer, stock_id, quantity):
    if quantity < 1:
        raise ValidationError("Quantity must be positive")
    stock = get_object_or_404(Stock.objects.select_for_update(), pk=stock_id)
    if stock.available < quantity:
        raise ValidationError("Insufficient stock. Choose a smaller quantity.")
    stock.available -= quantity
    stock.save(update_fields=["available"])
    order = Order.objects.create(
        buyer=buyer,
        stock=stock,
        quantity=quantity,
        total=stock.product.price * quantity,
        expires=now() + timedelta(minutes=15),
    )
    Event.objects.create(order=order, action="held", actor=buyer)
    return order


@transaction.atomic
def transition(pk, target, actor=None, reference=None, amount=None):
    from .tasks import invoice

    order = get_object_or_404(Order.objects.select_for_update(), pk=pk)
    if reference:
        event = Event.objects.filter(reference=reference).first()
        if event:
            if (
                event.order_id == pk
                and event.action == target
                and order.total == amount
            ):
                return order
            raise ValidationError("Payment reference conflict")
    if target == "paid":
        if amount != order.total:
            raise ValidationError("Incorrect payment amount")
        if now() >= order.expires:
            raise ValidationError("Reservation expired")
    if target == "expired" and now() < order.expires:
        raise ValidationError("Reservation still active")
    if (order.state, target) not in {
        ("held", "paid"),
        ("held", "expired"),
        ("paid", "refunded"),
    }:
        raise ValidationError("Invalid order transition")
    if target in ("expired", "refunded"):
        Stock.objects.filter(pk=order.stock_id).update(
            available=F("available") + order.quantity
        )
    order.state = target
    order.save(update_fields=["state"])
    Event.objects.create(order=order, action=target, actor=actor, reference=reference)
    if target == "paid":
        transaction.on_commit(lambda: invoice.delay(str(pk)), robust=True)
    return order
