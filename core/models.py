import uuid

from django.contrib.auth.models import User
from django.db import models
from django.db.models import Q


class Warehouse(models.Model):
    name = models.CharField(max_length=60, unique=True)

    def __str__(self):
        return self.name


class Product(models.Model):
    sku = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=100)
    price = models.PositiveIntegerField(help_text="Whole PKR")

    def __str__(self):
        return self.name


class Stock(models.Model):
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT)
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    available = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["warehouse", "product"], name="one_stock_row"
            )
        ]


class Order(models.Model):
    class State(models.TextChoices):
        HELD = "held"
        PAID = "paid"
        EXPIRED = "expired"
        REFUNDED = "refunded"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    buyer = models.ForeignKey(User, on_delete=models.PROTECT)
    stock = models.ForeignKey(Stock, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()
    total = models.PositiveBigIntegerField()
    created = models.DateTimeField(auto_now_add=True)
    expires = models.DateTimeField()
    state = models.CharField(max_length=10, choices=State, default=State.HELD)
    invoice = models.BinaryField(null=True)

    class Meta:
        indexes = [models.Index(fields=["state", "expires"])]
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gt=0), name="positive_quantity"
            )
        ]


class Event(models.Model):
    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="events")
    action = models.CharField(max_length=20)
    reference = models.CharField(max_length=100, unique=True, null=True)
    at = models.DateTimeField(auto_now_add=True)
    actor = models.ForeignKey(User, null=True, on_delete=models.PROTECT)
