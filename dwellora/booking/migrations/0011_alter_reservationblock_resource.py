import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("booking", "0010_reservation_completion_notifications"),
    ]

    operations = [
        migrations.AlterField(
            model_name="reservationblock",
            name="resource",
            field=models.ForeignKey(
                blank=True,
                help_text="Leave empty to block the entire listing's inventory.",
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="reservation_blocks",
                to="booking.bookableresource",
            ),
        ),
    ]
