from django.db import migrations, models
import django.db.models.deletion


TRIGGER_NAME = "booking_reservation_message_immutable"


def install_immutability_triggers(apps, schema_editor):
    vendor = schema_editor.connection.vendor
    table = schema_editor.quote_name("booking_reservation_message")
    trigger = schema_editor.quote_name(TRIGGER_NAME)

    if vendor == "postgresql":
        schema_editor.execute(
            f"""
            CREATE OR REPLACE FUNCTION booking_reject_reservation_message_mutation()
            RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION 'Reservation messages are append-only.';
            END;
            $$ LANGUAGE plpgsql;
            """
        )
        schema_editor.execute(
            f"""
            CREATE TRIGGER {trigger}
            BEFORE UPDATE OR DELETE ON {table}
            FOR EACH ROW
            EXECUTE FUNCTION booking_reject_reservation_message_mutation();
            """
        )
    elif vendor == "sqlite":
        schema_editor.execute(
            f"""
            CREATE TRIGGER {schema_editor.quote_name(TRIGGER_NAME + "_update")}
            BEFORE UPDATE ON {table}
            BEGIN
                SELECT RAISE(ABORT, 'Reservation messages are append-only.');
            END;
            """
        )
        schema_editor.execute(
            f"""
            CREATE TRIGGER {schema_editor.quote_name(TRIGGER_NAME + "_delete")}
            BEFORE DELETE ON {table}
            BEGIN
                SELECT RAISE(ABORT, 'Reservation messages are append-only.');
            END;
            """
        )


def remove_immutability_triggers(apps, schema_editor):
    vendor = schema_editor.connection.vendor
    trigger = schema_editor.quote_name(TRIGGER_NAME)
    if vendor == "postgresql":
        schema_editor.execute(f"DROP TRIGGER IF EXISTS {trigger} ON booking_reservation_message;")
        schema_editor.execute("DROP FUNCTION IF EXISTS booking_reject_reservation_message_mutation();")
    elif vendor == "sqlite":
        update_trigger = schema_editor.quote_name(f"{TRIGGER_NAME}_update")
        delete_trigger = schema_editor.quote_name(f"{TRIGGER_NAME}_delete")
        schema_editor.execute(f"DROP TRIGGER IF EXISTS {update_trigger};")
        schema_editor.execute(f"DROP TRIGGER IF EXISTS {delete_trigger};")


class Migration(migrations.Migration):
    dependencies = [
        ("booking", "0005_reservation_messages"),
    ]

    operations = [
        migrations.AlterField(
            model_name="reservationmessage",
            name="reservation",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="messages",
                to="booking.reservation",
            ),
        ),
        migrations.RunPython(
            install_immutability_triggers,
            remove_immutability_triggers,
        ),
    ]
