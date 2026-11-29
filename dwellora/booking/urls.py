from django.urls import path

from .views import (
    HostelBookingCreateView,
    HostelBookingDestroyView,
    HostelBookingUpdateView,
    HostelBookingView,
)

urlpatterns = [
    path('hostel_booking/', HostelBookingCreateView.as_view(), name='hostel_booking_create'),
    path('hostel_update/<int:pk>/', HostelBookingUpdateView.as_view(), name='hostel_booking_update'),
    path('hostel_view/', HostelBookingView.as_view(), name='hostel_booking_view'),
    path('hostel_delete/<int:pk>/', HostelBookingDestroyView.as_view(), name='hostel_booking_destroy'),
]

from .inventory_views import (
    ManagedListingReservationListView,
    MyReservationDetailView,
    MyReservationListView,
    PublicListingInventoryView,
    ReservationCancelView,
    ReservationConfirmView,
    ReservationHoldCreateView,
)

urlpatterns += [
    # Unified accommodation inventory and reservation API.
    path("listings/<int:listing_pk>/inventory/", PublicListingInventoryView.as_view(), name="listing_inventory"),
    path("listings/<int:listing_pk>/reservations/", ManagedListingReservationListView.as_view(), name="managed_listing_reservations"),
    path("reservations/holds/", ReservationHoldCreateView.as_view(), name="reservation_hold_create"),
    path("reservations/mine/", MyReservationListView.as_view(), name="my_reservations"),
    path("reservations/mine/<int:pk>/", MyReservationDetailView.as_view(), name="my_reservation_detail"),
    path("reservations/<int:pk>/confirm/", ReservationConfirmView.as_view(), name="reservation_confirm"),
    path("reservations/<int:pk>/cancel/", ReservationCancelView.as_view(), name="reservation_cancel"),
]
