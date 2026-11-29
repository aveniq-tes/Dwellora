import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("booking", "0002_accommodation_inventory"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ReservationStatusEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("event_type", models.CharField(choices=[("created", "Hold created"), ("confirmed", "Reservation confirmed"), ("cancelled", "Reservation cancelled"), ("rejected", "Reservation rejected"), ("expired", "Hold expired"), ("completed", "Stay completed")], max_length=20)),
                ("from_status", models.CharField(blank=True, choices=[("requested", "Requested"), ("held", "Temporarily held"), ("confirmed", "Confirmed"), ("cancelled", "Cancelled"), ("rejected", "Rejected"), ("expired", "Expired"), ("completed", "Completed")], max_length=20)),
                ("to_status", models.CharField(choices=[("requested", "Requested"), ("held", "Temporarily held"), ("confirmed", "Confirmed"), ("cancelled", "Cancelled"), ("rejected", "Rejected"), ("expired", "Expired"), ("completed", "Completed")], max_length=20)),
                ("note", models.CharField(blank=True, max_length=1000)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="reservation_status_events", to=settings.AUTH_USER_MODEL)),
                ("reservation", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="status_events", to="booking.reservation")),
            ],
            options={"db_table": "booking_reservation_status_event", "ordering": ["created_at", "pk"]},
        ),
        migrations.AddIndex(
            model_name="reservationstatusevent",
            index=models.Index(fields=["reservation", "created_at"], name="reservation_event_time_idx"),
        ),
    ]
