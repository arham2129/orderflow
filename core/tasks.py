from io import BytesIO

from django.utils.timezone import now
from reportlab.pdfgen.canvas import Canvas
from rest_framework.exceptions import ValidationError

from .celery import app
from .models import Order


@app.task
def invoice(pk):
    order = Order.objects.get(pk=pk)
    if order.state != "paid" or order.invoice:
        return
    buf = BytesIO()
    pdf = Canvas(buf)
    pdf.setFont("Helvetica-Bold", 24)
    pdf.drawString(54, 760, "OrderFlow   /   Payment receipt")
    pdf.setFont("Helvetica", 13)
    for i, line in enumerate(
        [
            str(order.pk),
            order.created.isoformat(),
            f"Stock #{order.stock_id}   x {order.quantity}",
            f"PKR {order.total:,}",
        ]
    ):
        pdf.drawString(54, 700 - i * 30, line)
    pdf.save()
    Order.objects.filter(pk=pk, state="paid").update(invoice=buf.getvalue())


@app.task
def maintain():
    from .services import transition

    for pk in Order.objects.filter(state="held", expires__lte=now()).values_list(
        "pk", flat=True
    ):
        try:
            transition(pk, "expired")
        except ValidationError:
            continue
    for pk in Order.objects.filter(state="paid", invoice=None).values_list(
        "pk", flat=True
    ):
        invoice.delay(str(pk))
