import hmac

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.db import IntegrityError
from django.db.models import Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import path
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response

from .models import Order, Stock, Warehouse
from .services import reserve, transition


class Basket(serializers.Serializer):
    stock_id = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=1, max_value=10000)


class Payment(serializers.Serializer):
    order = serializers.UUIDField()
    reference = serializers.CharField(max_length=100)
    amount = serializers.IntegerField(min_value=0)


class Receipt(serializers.ModelSerializer):
    class Meta:
        model = Order
        exclude = ["invoice"]


def visible(user):
    orders = (
        Order.objects.select_related("stock__product", "stock__warehouse")
        .defer("invoice")
        .order_by("-created")
    )
    return orders if user.is_staff else orders.filter(buyer=user)


@extend_schema(request=Basket, responses=Receipt)
@api_view(["GET", "POST"])
def orders(request):
    if request.method == "GET":
        return Response(Receipt(visible(request.user)[:100], many=True).data)
    s = Basket(data=request.data)
    s.is_valid(raise_exception=True)
    return Response(Receipt(reserve(request.user, **s.validated_data)).data, 201)


@extend_schema(
    request=Payment,
    responses=Receipt,
    parameters=[OpenApiParameter("X-Signature", str, location="header", required=True)],
)
@api_view(["POST"])
@permission_classes([])
@authentication_classes([])
def webhook(request):
    secret = settings.PAYMENT_SECRET.encode()
    expected = hmac.digest(secret, request.body, "sha256").hex()
    if not secret or not hmac.compare_digest(
        expected.encode(), request.headers.get("X-Signature", "").encode()
    ):
        return Response(status=403)
    s = Payment(data=request.data)
    s.is_valid(raise_exception=True)
    data = s.validated_data
    try:
        order = transition(
            data["order"], "paid", reference=data["reference"], amount=data["amount"]
        )
    except IntegrityError:
        return Response(status=409)
    return Response(Receipt(order).data)


@extend_schema(request=None, responses=Receipt)
@api_view(["POST"])
@permission_classes([IsAdminUser])
def refund(request, pk):
    return Response(Receipt(transition(pk, "refunded", actor=request.user)).data)


@extend_schema(request=None, responses=Receipt)
@api_view(["POST"])
@permission_classes([IsAdminUser])
def settle(request, pk):
    order = get_object_or_404(Order, pk=pk)
    return Response(
        Receipt(transition(pk, "paid", actor=request.user, amount=order.total)).data
    )


@extend_schema(responses={(200, "application/pdf"): bytes})
@api_view(["GET"])
def receipt(request, pk):
    o = get_object_or_404(visible(request.user), pk=pk, state="paid")
    if not o.invoice:
        return Response({"detail": "Receipt pending. Retry shortly."}, 202)
    return HttpResponse(bytes(o.invoice), content_type="application/pdf")


@login_required
def home(request):
    orders = visible(request.user)
    warehouses = cache.get_or_set(
        "locations", lambda: list(Warehouse.objects.order_by("name")), 60
    )
    stock = Stock.objects.select_related("warehouse", "product").order_by(
        "product__name"
    )
    selected = request.GET.get("warehouse", "")
    if selected.isdigit():
        stock = stock.filter(warehouse_id=selected)
    return render(
        request,
        "home.html",
        dict(
            stock=stock,
            warehouses=warehouses,
            selected=selected,
            orders=orders[:20],
            sales=orders.filter(state="paid").aggregate(s=Sum("total"))["s"] or 0,
            held=orders.filter(state="held").count(),
            paid=orders.filter(state="paid").count(),
        ),
    )


routes = [
    path("api/orders/", orders),
    path("api/payments/", webhook),
    path("api/orders/<uuid:pk>/refund/", refund),
    path("api/orders/<uuid:pk>/settle/", settle),
    path("api/orders/<uuid:pk>/receipt/", receipt),
]
