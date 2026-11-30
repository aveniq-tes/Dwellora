from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.exceptions import PermissionDenied
from rest_framework.views import APIView
from rest_framework.throttling import ScopedRateThrottle

from property.listing_models import Listing
from property.listing_views import public_listing_queryset

from .inventory_models import AccommodationType, BookableResource, Reservation, ReservationBlock
from .inventory_serializers import (
    AccommodationTypeSerializer,
    AccommodationTypeWriteSerializer,
    BookableResourceWriteSerializer,
    BookableResourceSummarySerializer,
    ReservationHoldCreateSerializer,
    ReservationSerializer,
    ReservationStatusEventSerializer,
    ReservationBlockSerializer,
)
from django.utils import timezone
from django.db import transaction
from django.db.models import Q, Sum

from .services import calculate_reservation_quote

from .services import (
    can_manage_listing,
    cancel_reservation,
    confirm_reservation,
    create_temporary_hold,
    reject_reservation,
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
            public_listing_queryset(),
            pk=self.kwargs["listing_pk"],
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
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "reservation_hold"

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
            reservation = confirm_reservation(reservation_id=reservation.pk, actor=request.user)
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


class ManagedAccommodationTypeListCreateView(APIView):
    """List and create accommodation categories for a listing the user manages."""

    permission_classes = [permissions.IsAuthenticated]

    def get_listing(self, listing_pk, user):
        listing = get_object_or_404(Listing.objects.select_related("authorization"), pk=listing_pk)
        if not can_manage_listing(user, listing):
            raise PermissionDenied("You are not authorised to manage this listing's inventory.")
        return listing

    def get(self, request, listing_pk):
        listing = self.get_listing(listing_pk, request.user)
        queryset = AccommodationType.objects.filter(listing=listing).prefetch_related("resources")
        return Response(AccommodationTypeSerializer(queryset, many=True).data)

    def post(self, request, listing_pk):
        listing = self.get_listing(listing_pk, request.user)
        if listing.offer_type == Listing.OfferType.SALE:
            return Response({"detail": "Sale listings cannot have accommodation inventory."}, status=400)
        serializer = AccommodationTypeWriteSerializer(
            data=request.data,
            context={"listing": listing},
        )
        serializer.is_valid(raise_exception=True)
        category = serializer.save(listing=listing)
        return Response(AccommodationTypeSerializer(category).data, status=status.HTTP_201_CREATED)


class ManagedAccommodationTypeDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def patch(self, request, listing_pk, type_pk):
        listing = get_object_or_404(Listing.objects.select_related("authorization"), pk=listing_pk)
        if not can_manage_listing(request.user, listing):
            raise PermissionDenied("You are not authorised to manage this listing's inventory.")
        category = get_object_or_404(AccommodationType, pk=type_pk, listing=listing)
        serializer = AccommodationTypeWriteSerializer(
            category,
            data=request.data,
            partial=True,
            context={"listing": listing},
        )
        serializer.is_valid(raise_exception=True)
        category = serializer.save()
        return Response(AccommodationTypeSerializer(category).data)


class ManagedResourceListCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get_context(self, request, listing_pk, type_pk):
        listing = get_object_or_404(Listing.objects.select_related("authorization"), pk=listing_pk)
        if not can_manage_listing(request.user, listing):
            raise PermissionDenied("You are not authorised to manage this listing's inventory.")
        category = get_object_or_404(AccommodationType, pk=type_pk, listing=listing)
        return category

    def get(self, request, listing_pk, type_pk):
        category = self.get_context(request, listing_pk, type_pk)
        resources = category.resources.all()
        return Response(BookableResourceSummarySerializer(resources, many=True).data)

    def post(self, request, listing_pk, type_pk):
        category = self.get_context(request, listing_pk, type_pk)
        serializer = BookableResourceWriteSerializer(
            data=request.data,
            context={"accommodation_type": category},
        )
        serializer.is_valid(raise_exception=True)
        resource = serializer.save(accommodation_type=category)
        return Response(BookableResourceSummarySerializer(resource).data, status=status.HTTP_201_CREATED)


class ManagedResourceDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @transaction.atomic
    def patch(self, request, listing_pk, resource_pk):
        listing = get_object_or_404(Listing.objects.select_related("authorization"), pk=listing_pk)
        if not can_manage_listing(request.user, listing):
            raise PermissionDenied("You are not authorised to manage this listing's inventory.")
        resource = get_object_or_404(
            BookableResource.objects.select_for_update(of=("self",)),
            pk=resource_pk,
            accommodation_type__listing=listing,
        )
        serializer = BookableResourceWriteSerializer(
            resource,
            data=request.data,
            partial=True,
            context={"accommodation_type": resource.accommodation_type},
        )
        serializer.is_valid(raise_exception=True)
        resource = serializer.save()
        return Response(BookableResourceSummarySerializer(resource).data)


class ReservationRejectView(APIView):
    """Allow a current listing manager to reject a temporary hold."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        note = request.data.get("note", "")
        if not isinstance(note, str) or len(note) > 1000:
            return Response({"note": "Use a text note of at most 1000 characters."}, status=400)
        reservation = get_object_or_404(Reservation, pk=pk)
        if not can_manage_listing(request.user, reservation.listing):
            raise PermissionDenied("You are not authorised to manage this reservation.")
        try:
            reservation = reject_reservation(
                reservation_id=reservation.pk,
                actor=request.user,
                note=note,
            )
        except DjangoValidationError as exc:
            return validation_error_response(exc)
        return Response(ReservationSerializer(reservation).data)


class ReservationStatusHistoryView(generics.ListAPIView):
    serializer_class = ReservationStatusEventSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        reservation = get_object_or_404(
            Reservation.objects.select_related("listing__authorization"),
            pk=self.kwargs["pk"],
        )
        if (
            reservation.customer_id != self.request.user.pk
            and not can_manage_listing(self.request.user, reservation.listing)
        ):
            raise PermissionDenied("You are not authorised to view this reservation's history.")
        return reservation.status_events.select_related("actor").all()


class PublicListingAvailabilityView(APIView):
    """Date-aware availability and server-calculated quotes for a public listing."""

    permission_classes = [permissions.AllowAny]

    def get(self, request, listing_pk):
        listing = get_object_or_404(public_listing_queryset(), pk=listing_pk)
        start_raw = request.query_params.get("start_date")
        end_raw = request.query_params.get("end_date")
        quantity_raw = request.query_params.get("quantity", "1")
        if not start_raw or not end_raw:
            return Response(
                {"detail": "start_date and end_date are required (YYYY-MM-DD)."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        from datetime import date
        try:
            start_date = date.fromisoformat(start_raw)
            end_date = date.fromisoformat(end_raw)
            quantity = int(quantity_raw)
        except (ValueError, TypeError):
            return Response({"detail": "Dates must use YYYY-MM-DD and quantity must be an integer."}, status=400)
        if end_date <= start_date or quantity < 1:
            return Response({"detail": "A valid date range and positive quantity are required."}, status=400)

        now = timezone.now()
        categories = AccommodationType.objects.filter(listing=listing, is_active=True).prefetch_related("resources")
        results = []
        for category in categories:
            resource_results = []
            for resource in category.resources.filter(is_active=True):
                overlapping = resource.allocations.filter(
                    reservation__start_date__lt=end_date,
                    reservation__end_date__gt=start_date,
                ).filter(
                    Q(reservation__status=Reservation.Status.CONFIRMED)
                    | Q(reservation__status=Reservation.Status.HELD, reservation__expires_at__gt=now)
                ).aggregate(total=Sum("quantity"))["total"] or 0
                remaining = max(0, resource.capacity - overlapping)
                if resource.inventory_mode == BookableResource.InventoryMode.EXCLUSIVE:
                    remaining = 1 if overlapping == 0 else 0
                blocked = ReservationBlock.objects.filter(
                    listing=listing,
                    start_date__lt=end_date,
                    end_date__gt=start_date,
                ).filter(Q(resource__isnull=True) | Q(resource=resource)).exists()
                if blocked:
                    remaining = 0
                try:
                    quote = calculate_reservation_quote(category, start_date, end_date, quantity)
                    quote_value = str(quote)
                    quote_error = None
                except DjangoValidationError as exc:
                    quote_value = None
                    quote_error = getattr(exc, "message_dict", None) or exc.messages
                resource_results.append({
                    "resource_id": resource.pk,
                    "code": resource.code,
                    "name": resource.name,
                    "resource_kind": resource.resource_kind,
                    "inventory_mode": resource.inventory_mode,
                    "capacity": resource.capacity,
                    "available_quantity": remaining,
                    "available": remaining >= quantity,
                    "quoted_total": quote_value if remaining >= quantity else None,
                    "quote_error": quote_error,
                })
            results.append({
                "accommodation_type_id": category.pk,
                "name": category.name,
                "pricing_unit": category.pricing_unit,
                "base_price": str(category.base_price),
                "currency": category.currency,
                "resources": resource_results,
            })
        return Response({
            "listing_id": listing.pk,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "quantity": quantity,
            "accommodation_types": results,
        })


class ManagedReservationBlockListCreateView(APIView):
    """List and create blocked date ranges for a listing the user manages."""
    permission_classes = [permissions.IsAuthenticated]

    def get_listing(self, listing_pk, user):
        listing = get_object_or_404(Listing.objects.select_related("authorization"), pk=listing_pk)
        if not can_manage_listing(user, listing):
            raise PermissionDenied("You are not authorised to manage this listing's calendar.")
        return listing

    def get(self, request, listing_pk):
        listing = self.get_listing(listing_pk, request.user)
        queryset = ReservationBlock.objects.filter(listing=listing).select_related("resource")
        start = request.query_params.get("start_date")
        end = request.query_params.get("end_date")
        if start:
            queryset = queryset.filter(end_date__gt=start)
        if end:
            queryset = queryset.filter(start_date__lt=end)
        return Response(ReservationBlockSerializer(queryset, many=True).data)

    @transaction.atomic
    def post(self, request, listing_pk):
        listing = self.get_listing(listing_pk, request.user)
        serializer = ReservationBlockSerializer(data=request.data, context={"listing": listing})
        serializer.is_valid(raise_exception=True)
        start, end = serializer.validated_data["start_date"], serializer.validated_data["end_date"]
        resource = serializer.validated_data.get("resource")
        resources = BookableResource.objects.filter(accommodation_type__listing=listing)
        if resource:
            resources = resources.filter(pk=resource.pk)
        list(resources.select_for_update().values_list("pk", flat=True))
        now = timezone.now()
        reservations = Reservation.objects.filter(
            listing=listing,
            start_date__lt=end,
            end_date__gt=start,
        ).filter(Q(status=Reservation.Status.CONFIRMED)|Q(status=Reservation.Status.HELD,expires_at__gt=now))
        if resource:
            reservations = reservations.filter(allocations__resource=resource)
        if reservations.exists():
            return Response({"detail":"Cannot block dates that contain active holds or confirmed reservations."},status=409)
        block = serializer.save(listing=listing,created_by=request.user)
        return Response(ReservationBlockSerializer(block).data,status=status.HTTP_201_CREATED)


class ManagedReservationBlockDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def delete(self, request, listing_pk, block_pk):
        listing = get_object_or_404(Listing.objects.select_related("authorization"), pk=listing_pk)
        if not can_manage_listing(request.user, listing):
            raise PermissionDenied("You are not authorised to manage this listing's calendar.")
        block = get_object_or_404(ReservationBlock,pk=block_pk,listing=listing)
        block.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
