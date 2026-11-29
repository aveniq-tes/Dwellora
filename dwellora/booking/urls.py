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

from .messaging_views import ReservationMessagesView, ReservationConversationReadView

from .inventory_views import (
    ManagedListingReservationListView,
    ManagedAccommodationTypeListCreateView,
    ManagedAccommodationTypeDetailView,
    ManagedResourceListCreateView,
    ManagedResourceDetailView,
    MyReservationDetailView,
    MyReservationListView,
    PublicListingInventoryView,
    PublicListingAvailabilityView,
    ReservationCancelView,
    ReservationConfirmView,
    ReservationRejectView,
    ReservationStatusHistoryView,
    ReservationHoldCreateView,
    ManagedReservationBlockListCreateView,
    ManagedReservationBlockDetailView,
)

urlpatterns += [
    # Unified accommodation inventory and reservation API.
    path("listings/<int:listing_pk>/inventory/", PublicListingInventoryView.as_view(), name="listing_inventory"),
    path("listings/<int:listing_pk>/availability/", PublicListingAvailabilityView.as_view(), name="listing_availability"),
    path("listings/<int:listing_pk>/reservations/", ManagedListingReservationListView.as_view(), name="managed_listing_reservations"),
    path("reservations/holds/", ReservationHoldCreateView.as_view(), name="reservation_hold_create"),
    path("reservations/mine/", MyReservationListView.as_view(), name="my_reservations"),
    path("reservations/mine/<int:pk>/", MyReservationDetailView.as_view(), name="my_reservation_detail"),
    path("reservations/<int:pk>/confirm/", ReservationConfirmView.as_view(), name="reservation_confirm"),
    path("reservations/<int:pk>/cancel/", ReservationCancelView.as_view(), name="reservation_cancel"),
    path("reservations/<int:pk>/messages/", ReservationMessagesView.as_view(), name="reservation_messages"),
    path("reservations/<int:pk>/messages/read/", ReservationConversationReadView.as_view(), name="reservation_messages_read"),
]

urlpatterns += [
    path("listings/<int:listing_pk>/inventory/manage/", ManagedAccommodationTypeListCreateView.as_view(), name="managed_accommodation_types"),
    path("listings/<int:listing_pk>/inventory/types/<int:type_pk>/", ManagedAccommodationTypeDetailView.as_view(), name="managed_accommodation_type_detail"),
    path("listings/<int:listing_pk>/inventory/types/<int:type_pk>/resources/", ManagedResourceListCreateView.as_view(), name="managed_resources"),
    path("listings/<int:listing_pk>/inventory/resources/<int:resource_pk>/", ManagedResourceDetailView.as_view(), name="managed_resource_detail"),
    path("reservations/<int:pk>/reject/", ReservationRejectView.as_view(), name="reservation_reject"),
    path("reservations/<int:pk>/history/", ReservationStatusHistoryView.as_view(), name="reservation_status_history"),
    path("listings/<int:listing_pk>/calendar/blocks/", ManagedReservationBlockListCreateView.as_view(), name="managed_reservation_blocks"),
    path("listings/<int:listing_pk>/calendar/blocks/<int:block_pk>/", ManagedReservationBlockDetailView.as_view(), name="managed_reservation_block_detail"),
]


from .notification_views import ReservationNotificationInboxView, ReservationNotificationReadView

urlpatterns += [
    path("notifications/", ReservationNotificationInboxView.as_view(), name="reservation_notification_inbox"),
    path("notifications/<int:pk>/read/", ReservationNotificationReadView.as_view(), name="reservation_notification_read"),
]
