from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("booking", "0003_reservation_status_history"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ReservationMessage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("body", models.TextField(max_length=4000)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("reservation", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="messages", to="booking.reservation")),
                ("sender", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="reservation_messages_sent", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "db_table": "booking_reservation_message",
                "ordering": ["created_at", "pk"],
            },
        ),
        migrations.AddIndex(
            model_name="reservationmessage",
            index=models.Index(fields=["reservation", "created_at"], name="reservation_msg_time_idx"),
        ),
    ]
