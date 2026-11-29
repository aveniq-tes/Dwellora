from django.core.management.base import BaseCommand
from django.utils import timezone

from booking.inventory_models import Reservation
from booking.services import expire_reservation_holds


class Command(BaseCommand):
    help = "Expire elapsed reservation holds and append their status-history events."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report how many holds would expire without changing records.",
        )

    def handle(self, *args, **options):
        now = timezone.now()
        queryset = Reservation.objects.filter(
            status=Reservation.Status.HELD,
            expires_at__lte=now,
        )
        if options["dry_run"]:
            count = queryset.count()
            self.stdout.write(self.style.WARNING(f"{count} elapsed hold(s) would be expired."))
            return

        count = expire_reservation_holds(now=now)
        self.stdout.write(self.style.SUCCESS(f"Expired {count} reservation hold(s)."))
