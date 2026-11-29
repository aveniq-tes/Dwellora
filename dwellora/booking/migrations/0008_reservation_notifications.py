from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("booking", "0007_reservation_conversation_state"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ReservationNotification",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("event_type", models.CharField(choices=[("message_received", "New reservation message")], default="message_received", max_length=32)),
                ("read_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("message", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="notifications", to="booking.reservationmessage")),
                ("recipient", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="reservation_notifications", to=settings.AUTH_USER_MODEL)),
                ("reservation", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="notifications", to="booking.reservation")),
            ],
            options={
                "db_table": "booking_reservation_notification",
                "ordering": ["-created_at", "-pk"],
            },
        ),
        migrations.AddConstraint(
            model_name="reservationnotification",
            constraint=models.UniqueConstraint(fields=("recipient", "message", "event_type"), name="unique_reservation_message_notification"),
        ),
        migrations.AddIndex(
            model_name="reservationnotification",
            index=models.Index(fields=["recipient", "read_at", "-created_at"], name="res_notif_inbox_idx"),
        ),
    ]
