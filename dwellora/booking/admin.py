from django.contrib import admin
from unfold.admin import ModelAdmin, TabularInline

from .models import (
    AccommodationType,
    BookableResource,
    HostelBooking,
    Reservation,
    ReservationAllocation,
    ReservationStatusEvent,
)


@admin.register(HostelBooking)
class HostelBookingAdmin(ModelAdmin):
    list_display = ("id", "hostel", "start_date", "end_date", "created_at")
    list_filter = ("start_date", "end_date")
    search_fields = ("hostel__unit_name",)


class ReservationAllocationInline(TabularInline):
    model = ReservationAllocation
    extra = 0
    autocomplete_fields = ("resource",)


@admin.register(AccommodationType)
class AccommodationTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "listing", "pricing_unit", "base_price", "currency", "is_active")
    list_filter = ("pricing_unit", "is_active", "currency")
    search_fields = ("name", "listing__headline", "listing__property__title")
    readonly_fields = tuple(field.name for field in AccommodationType._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(BookableResource)
class BookableResourceAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "accommodation_type", "resource_kind", "inventory_mode", "capacity", "is_active")
    list_filter = ("resource_kind", "inventory_mode", "is_active")
    search_fields = ("code", "name", "accommodation_type__name", "accommodation_type__listing__headline")
    autocomplete_fields = ("accommodation_type",)
    readonly_fields = tuple(field.name for field in BookableResource._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    list_display = ("id", "customer", "listing", "start_date", "end_date", "status", "quoted_total", "currency")
    list_filter = ("status", "pricing_unit", "currency", "start_date")
    search_fields = ("customer__username", "listing__headline", "listing__property__title")
    readonly_fields = tuple(field.name for field in Reservation._meta.fields)
    inlines = ()

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ReservationStatusEvent)
class ReservationStatusEventAdmin(admin.ModelAdmin):
    list_display = ("reservation", "event_type", "from_status", "to_status", "actor", "created_at")
    list_filter = ("event_type", "to_status", "created_at")
    search_fields = ("reservation__id", "actor__username", "note")
    readonly_fields = ("reservation", "event_type", "from_status", "to_status", "actor", "note", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
