from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("booking", "0008_reservation_notifications"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="reservationnotification",
            name="unique_reservation_message_notification",
        ),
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
                ],
                default="message_received",
                max_length=32,
            ),
        ),
        migrations.AlterField(
            model_name="reservationnotification",
            name="message",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="notifications",
                to="booking.reservationmessage",
            ),
        ),
        migrations.AddField(
            model_name="reservationnotification",
            name="status_event",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="notifications",
                to="booking.reservationstatusevent",
            ),
        ),
        migrations.AddConstraint(
            model_name="reservationnotification",
            constraint=models.UniqueConstraint(
                condition=models.Q(message__isnull=False),
                fields=("recipient", "message", "event_type"),
                name="unique_reservation_message_notification",
            ),
        ),
        migrations.AddConstraint(
            model_name="reservationnotification",
            constraint=models.UniqueConstraint(
                condition=models.Q(status_event__isnull=False),
                fields=("recipient", "status_event"),
                name="unique_reservation_status_notification",
            ),
        ),
        migrations.AddConstraint(
            model_name="reservationnotification",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(message__isnull=False, status_event__isnull=True)
                    | models.Q(message__isnull=True, status_event__isnull=False)
                ),
                name="reservation_notification_one_source",
            ),
        ),
    ]
