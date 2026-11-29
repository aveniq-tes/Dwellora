from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("booking", "0009_reservation_status_notifications"),
    ]

    operations = [
        migrations.AlterField(
            model_name="reservationnotification",
            name="event_type",
            field=models.CharField(
                choices=[
                    ("message_received", "New reservation message"),
                    ("reservation_created", "New reservation request"),
                    ("reservation_confirmed", "Reservation confirmed"),
                    ("reservation_cancelled", "Reservation cancelled"),
                    ("reservation_rejected", "Reservation rejected"),
                    ("reservation_expired", "Reservation hold expired"),
                    ("reservation_completed", "Reservation stay completed"),
                ],
                default="message_received",
                max_length=32,
            ),
        ),
    ]
