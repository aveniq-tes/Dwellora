from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers

from property.listing_models import Listing

from .inventory_models import (
    AccommodationType,
    BookableResource,
    Reservation,
    ReservationAllocation,
    ReservationStatusEvent,
    ReservationBlock,
)


class BookableResourceSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = BookableResource
        fields = ("id", "code", "name", "resource_kind", "inventory_mode", "capacity", "is_active")
        read_only_fields = fields


class AccommodationTypeSerializer(serializers.ModelSerializer):
    resources = serializers.SerializerMethodField()

    class Meta:
        model = AccommodationType
        fields = (
            "id", "name", "description", "pricing_unit", "base_price",
            "currency", "is_active", "resources",
        )
        read_only_fields = fields

    def get_resources(self, obj):
        resources = obj.resources.all()
        return BookableResourceSummarySerializer(resources, many=True).data


class ReservationHoldCreateSerializer(serializers.Serializer):
    resource_id = serializers.IntegerField(min_value=1)
    start_date = serializers.DateField()
    end_date = serializers.DateField()
    quantity = serializers.IntegerField(min_value=1, default=1)
    customer_note = serializers.CharField(max_length=2000, required=False, allow_blank=True, default="")

    def validate(self, attrs):
        if attrs["end_date"] <= attrs["start_date"]:
            raise serializers.ValidationError({
                "end_date": "End date must be after start date."
            })
        return attrs


class ReservationAllocationReadSerializer(serializers.ModelSerializer):
    resource_code = serializers.CharField(source="resource.code", read_only=True)
    accommodation_type = serializers.CharField(
        source="resource.accommodation_type.name", read_only=True
    )
    resource_kind = serializers.CharField(source="resource.resource_kind", read_only=True)

    class Meta:
        model = ReservationAllocation
        fields = ("resource_code", "accommodation_type", "resource_kind", "quantity")
        read_only_fields = fields


class ReservationSerializer(serializers.ModelSerializer):
    listing_headline = serializers.CharField(source="listing.headline", read_only=True)
    allocations = ReservationAllocationReadSerializer(many=True, read_only=True)
    customer_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = Reservation
        fields = (
            "id", "listing", "listing_headline", "customer_id",
            "start_date", "end_date", "status", "expires_at",
            "quoted_total", "currency", "pricing_unit", "customer_note",
            "allocations", "created_at", "updated_at",
        )
        read_only_fields = fields


class AccommodationTypeWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = AccommodationType
        fields = ("id", "name", "description", "pricing_unit", "base_price", "currency", "is_active")
        read_only_fields = ("id",)

    def validate(self, attrs):
        instance = self.instance or AccommodationType(listing=self.context["listing"])
        for key, value in attrs.items():
            setattr(instance, key, value)
        instance.listing = self.context["listing"]
        try:
            instance.full_clean()
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.message_dict if hasattr(exc, 'message_dict') else exc.messages)
        return attrs


class BookableResourceWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = BookableResource
        fields = ("id", "code", "name", "resource_kind", "inventory_mode", "capacity", "is_active")
        read_only_fields = ("id",)

    def validate(self, attrs):
        instance = self.instance or BookableResource(
            accommodation_type=self.context["accommodation_type"]
        )
        for key, value in attrs.items():
            setattr(instance, key, value)
        instance.accommodation_type = self.context["accommodation_type"]
        try:
            instance.full_clean()
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.message_dict if hasattr(exc, "message_dict") else exc.messages)

        if self.instance and "capacity" in attrs:
            allocations = self.instance.allocations.filter(
                Q(reservation__status="confirmed")
                | Q(reservation__status="held", reservation__expires_at__gt=timezone.now())
            ).values_list("quantity", "reservation__start_date", "reservation__end_date")
            events = []
            for quantity, start_date, end_date in allocations:
                events.append((start_date, 1, quantity))
                events.append((end_date, 0, -quantity))
            load = maximum = 0
            for _, _, delta in sorted(events):
                load += delta
                maximum = max(maximum, load)
            if attrs["capacity"] < maximum:
                raise serializers.ValidationError({
                    "capacity": "Capacity cannot be reduced below existing overlapping reservations."
                })
        return attrs


class ReservationBlockSerializer(serializers.ModelSerializer):
    resource_code = serializers.CharField(source="resource.code", read_only=True, allow_null=True)

    class Meta:
        model = ReservationBlock
        fields = ("id", "listing", "resource", "resource_code", "start_date", "end_date", "reason", "created_by", "created_at")
        read_only_fields = ("id", "listing", "created_by", "created_at", "resource_code")

    def validate(self, attrs):
        start = attrs.get("start_date", self.instance.start_date if self.instance else None)
        end = attrs.get("end_date", self.instance.end_date if self.instance else None)
        if start and end and end <= start:
            raise serializers.ValidationError({"end_date": "Block end date must be after start date."})
        resource = attrs.get("resource", self.instance.resource if self.instance else None)
        listing = self.context["listing"]
        if resource and resource.accommodation_type.listing_id != listing.pk:
            raise serializers.ValidationError({"resource": "Choose inventory belonging to this listing."})
        return attrs


class ReservationStatusEventSerializer(serializers.ModelSerializer):
    actor_id = serializers.IntegerField(read_only=True)
    actor_username = serializers.CharField(source="actor.username", read_only=True, allow_null=True)

    class Meta:
        model = ReservationStatusEvent
        fields = ("id", "event_type", "from_status", "to_status", "actor_id", "actor_username", "note", "created_at")
        read_only_fields = fields
