import os

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    def handle(self, *args, **options):
        user, created = User.objects.get_or_create(username="demo")
        if created:
            user.set_password(os.environ.get("DEMO_PASSWORD", "demo-local"))
            user.save()
        from core.models import Product, Stock, Warehouse
        from core.services import reserve, transition
        from core.tasks import invoice

        if created:
            user.is_staff = True
            user.save()
        for k, (name, price) in enumerate(
            [
                ("Canvas tote", 1850),
                ("Desk lamp", 6200),
                ("Field notebook", 750),
                ("Oak tray", 2400),
            ]
        ):
            product, _ = Product.objects.get_or_create(
                sku=f"OF-20{k}", defaults=dict(name=name, price=price)
            )
            for j, place in enumerate(["Gulberg", "Model Town"]):
                w, _ = Warehouse.objects.get_or_create(name=place)
                s, new = Stock.objects.get_or_create(
                    warehouse=w,
                    product=product,
                    defaults=dict(available=12 + 6 * k - j * 8),
                )
                if new and j == 0:
                    o = reserve(user, s.pk, k + 1)
                    if k != 1:
                        transition(o.id, "paid", actor=user, amount=o.total)
                        invoice(str(o.id))
