import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("booking", "0003_reservation_status_history"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ReservationBlock",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("start_date", models.DateField()),
                ("end_date", models.DateField()),
                ("reason", models.CharField(blank=True, max_length=250)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="created_reservation_blocks", to=settings.AUTH_USER_MODEL)),
                ("listing", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="reservation_blocks", to="property.listing")),
                ("resource", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="reservation_blocks", to="booking.bookableresource")),
            ],
            options={"db_table": "booking_reservation_block", "ordering": ["start_date", "created_at"]},
        ),
        migrations.AddIndex(
            model_name="reservationblock",
            index=models.Index(fields=["listing", "start_date", "end_date"], name="reservation_block_dates_idx"),
        ),
        migrations.AddConstraint(
            model_name="reservationblock",
            constraint=models.CheckConstraint(condition=models.Q(("end_date__gt", models.F("start_date"))), name="reservation_block_end_after_start"),
        ),
    ]
