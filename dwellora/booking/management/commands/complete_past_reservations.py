from django.core.management.base import BaseCommand
from django.utils import timezone

from booking.inventory_models import Reservation
from booking.services import complete_past_reservations


class Command(BaseCommand):
    help = "Complete confirmed reservations whose checkout date has arrived."

    def add_arguments(self, parser):
        parser.add_argument(
            "--as-of",
            type=lambda value: __import__("datetime").date.fromisoformat(value),
            help="Optional local date (YYYY-MM-DD) for controlled runs and testing.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report eligible reservations without changing records.",
        )

    def handle(self, *args, **options):
        as_of_date = options["as_of"] or timezone.localdate()
        eligible = Reservation.objects.filter(
            status=Reservation.Status.CONFIRMED,
            end_date__lte=as_of_date,
        )
        if options["dry_run"]:
            count = eligible.count()
            self.stdout.write(
                self.style.WARNING(f"{count} confirmed reservation(s) would be completed.")
            )
            return

        count = complete_past_reservations(as_of_date=as_of_date)
        self.stdout.write(
            self.style.SUCCESS(f"Completed {count} reservation(s) as of {as_of_date}.")
        )
