from django.db import models
from hostels.models import HostelUnit


class HostelBooking(models.Model):
    hostel = models.ForeignKey(HostelUnit, on_delete=models.CASCADE)
    start_date = models.DateField()
    end_date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return (
            f'{self.hostel.unit_name} - '
            f'{self.start_date:%Y-%m-%d} to {self.end_date:%Y-%m-%d}'
        )

# Unified accommodation inventory and reservation domain. Kept separate to
# preserve the legacy HostelBooking model and its existing API during migration.
from .inventory_models import (  # noqa: E402,F401
    AccommodationType,
    BookableResource,
    Reservation,
    ReservationAllocation,
    ReservationStatusEvent,
)

from .messaging_models import (  # noqa: E402,F401
    ReservationMessage,
    ReservationConversationState,
)
