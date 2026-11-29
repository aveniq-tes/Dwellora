from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.exceptions import PermissionDenied
from rest_framework.views import APIView

from property.listing_models import Listing

from .inventory_models import AccommodationType, BookableResource, Reservation
from .inventory_serializers import (
    AccommodationTypeSerializer,
    ReservationHoldCreateSerializer,
    ReservationSerializer,
)
from .services import (
    can_manage_listing,
    cancel_reservation,
    confirm_reservation,
    create_temporary_hold,
)


def validation_error_response(exc):
    detail = getattr(exc, "message_dict", None) or exc.messages
    return Response({"detail": detail}, status=status.HTTP_400_BAD_REQUEST)


class PublicListingInventoryView(generics.ListAPIView):
    """Publicly show active bookable options for a published listing."""

    serializer_class = AccommodationTypeSerializer
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):
        listing = get_object_or_404(
            Listing,
            pk=self.kwargs["listing_pk"],
            status=Listing.Status.PUBLISHED,
            offer_type__in=(Listing.OfferType.RENT, Listing.OfferType.SHORT_STAY),
        )
        return (
            AccommodationType.objects.filter(listing=listing, is_active=True)
            .prefetch_related(
                Prefetch(
                    "resources",
                    queryset=BookableResource.objects.filter(is_active=True).order_by("code"),
                )
            )
            .order_by("name")
        )


class ReservationHoldCreateView(APIView):
    """Create a short-lived inventory hold; the server calculates the quote."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        payload = ReservationHoldCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            reservation = create_temporary_hold(
                customer=request.user,
                **payload.validated_data,
            )
        except BookableResource.DoesNotExist:
            return Response(
                {"detail": "The selected accommodation resource does not exist."},
                status=status.HTTP_404_NOT_FOUND,
            )
        except DjangoValidationError as exc:
            return validation_error_response(exc)
        reservation = (
            Reservation.objects.select_related("listing")
            .prefetch_related("allocations__resource__accommodation_type")
            .get(pk=reservation.pk)
        )
        return Response(
            ReservationSerializer(reservation, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class MyReservationListView(generics.ListAPIView):
    serializer_class = ReservationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return (
            Reservation.objects.filter(customer=self.request.user)
            .select_related("listing")
            .prefetch_related("allocations__resource__accommodation_type")
        )


class MyReservationDetailView(generics.RetrieveAPIView):
    serializer_class = ReservationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return (
            Reservation.objects.filter(customer=self.request.user)
            .select_related("listing")
            .prefetch_related("allocations__resource__accommodation_type")
        )


class ReservationConfirmView(APIView):
    """A customer can confirm only their own active temporary hold."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        reservation = get_object_or_404(Reservation, pk=pk, customer=request.user)
        try:
            reservation = confirm_reservation(reservation_id=reservation.pk)
        except DjangoValidationError as exc:
            return validation_error_response(exc)
        reservation = (
            Reservation.objects.select_related("listing")
            .prefetch_related("allocations__resource__accommodation_type")
            .get(pk=reservation.pk)
        )
        return Response(ReservationSerializer(reservation).data)


class ReservationCancelView(APIView):
    """Customers and currently authorised listing managers may cancel."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        reservation = get_object_or_404(
            Reservation.objects.select_related("listing__authorization"),
            pk=pk,
        )
        if (
            reservation.customer_id != request.user.pk
            and not can_manage_listing(request.user, reservation.listing)
        ):
            return Response(
                {"detail": "You do not have access to this reservation."},
                status=status.HTTP_404_NOT_FOUND,
            )
        try:
            reservation = cancel_reservation(
                reservation_id=reservation.pk,
                actor=request.user,
            )
        except DjangoValidationError as exc:
            return validation_error_response(exc)
        return Response(ReservationSerializer(reservation).data)


class ManagedListingReservationListView(generics.ListAPIView):
    """Private reservation workspace for the listing owner or current delegate."""

    serializer_class = ReservationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        listing = get_object_or_404(
            Listing.objects.select_related("authorization"),
            pk=self.kwargs["listing_pk"],
        )
        if not can_manage_listing(self.request.user, listing):
            raise PermissionDenied("You are not authorised to manage this listing's reservations.")
        return (
            Reservation.objects.filter(listing=listing)
            .select_related("listing", "customer")
            .prefetch_related("allocations__resource__accommodation_type")
            .order_by("-created_at")
        )
