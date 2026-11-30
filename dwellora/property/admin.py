from django.contrib import admin, messages
from unfold.admin import ModelAdmin
from django.core.exceptions import ValidationError

from .listing_models import PractitionerLicense, PropertyOwnership, ListingAuthorization, Listing, ListingAvailabilityConfirmation, ListingCharge, ListingPhoto


@admin.register(PropertyOwnership)
class PropertyOwnershipAdmin(ModelAdmin):
    list_display = ("property", "claimant", "ownership_type", "status", "submitted_at", "reviewed_by", "reviewed_at")
    list_filter = ("status", "ownership_type", "submitted_at")
    search_fields = ("property__title", "claimant__username", "claimant__email", "evidence_type")
    readonly_fields = ("status", "submitted_at", "reviewed_by", "reviewed_at", "review_note")
    actions = ("verify_claims", "reject_claims", "revoke_claims")

    @admin.action(description="Verify selected ownership claims")
    def verify_claims(self, request, queryset):
        count = 0
        for claim in queryset:
            try:
                claim.review(request.user, PropertyOwnership.Status.VERIFIED, "Reviewed in Django admin.")
                count += 1
            except ValidationError as exc:
                self.message_user(request, f"{claim}: {exc}", level=messages.ERROR)
        self.message_user(request, f"Verified {count} ownership claim(s).")

    @admin.action(description="Reject selected ownership claims")
    def reject_claims(self, request, queryset):
        count = 0
        for claim in queryset:
            try:
                claim.review(request.user, PropertyOwnership.Status.REJECTED, "Rejected in Django admin.")
                count += 1
            except ValidationError as exc:
                self.message_user(request, f"{claim}: {exc}", level=messages.ERROR)
        self.message_user(request, f"Rejected {count} ownership claim(s).")

    @admin.action(description="Revoke selected ownership claims")
    def revoke_claims(self, request, queryset):
        count = 0
        for claim in queryset:
            try:
                claim.review(request.user, PropertyOwnership.Status.REVOKED, "Revoked in Django admin.")
                count += 1
            except ValidationError as exc:
                self.message_user(request, f"{claim}: {exc}", level=messages.ERROR)
        self.message_user(request, f"Revoked {count} ownership claim(s).")


@admin.register(ListingAuthorization)
class ListingAuthorizationAdmin(ModelAdmin):
    list_display = ("property", "ownership", "lister", "authority_type", "status", "valid_from", "valid_until", "reviewed_by")
    list_filter = ("status", "authority_type", "valid_until")
    search_fields = ("property__title", "lister__username", "ownership__claimant__username")
    readonly_fields = ("status", "reviewed_by", "reviewed_at", "review_note")
    actions = ("approve_authorizations", "reject_authorizations", "revoke_authorizations")

    @admin.action(description="Approve selected listing authorizations")
    def approve_authorizations(self, request, queryset):
        count = 0
        for authorization in queryset:
            try:
                authorization.review(request.user, ListingAuthorization.Status.APPROVED, "Approved in Django admin.")
                count += 1
            except ValidationError as exc:
                self.message_user(request, f"{authorization}: {exc}", level=messages.ERROR)
        self.message_user(request, f"Approved {count} authorization(s).")

    @admin.action(description="Reject selected listing authorizations")
    def reject_authorizations(self, request, queryset):
        count = 0
        for authorization in queryset:
            try:
                authorization.review(request.user, ListingAuthorization.Status.REJECTED, "Rejected in Django admin.")
                count += 1
            except ValidationError as exc:
                self.message_user(request, f"{authorization}: {exc}", level=messages.ERROR)
        self.message_user(request, f"Rejected {count} authorization(s).")

    @admin.action(description="Revoke selected listing authorizations")
    def revoke_authorizations(self, request, queryset):
        count = 0
        for authorization in queryset:
            try:
                authorization.review(request.user, ListingAuthorization.Status.REVOKED, "Revoked in Django admin.")
                count += 1
            except ValidationError as exc:
                self.message_user(request, f"{authorization}: {exc}", level=messages.ERROR)
        self.message_user(request, f"Revoked {count} authorization(s).")


@admin.register(Listing)
class ListingAdmin(ModelAdmin):
    list_display = ("headline", "property", "lister", "offer_type", "price", "currency", "status", "availability_confirmed_at", "created_at")
    list_filter = ("status", "offer_type", "currency", "billing_period", "created_at")
    search_fields = ("headline", "property__title", "lister__username", "lister__email")
    readonly_fields = ("status", "created_at", "updated_at", "published_at", "moderated_by", "moderated_at", "availability_confirmed_at", "moderation_note")
    actions = ("publish_submitted", "reject_submitted", "remove_listings", "pause_listings")

    @admin.action(description="Publish selected submitted listings")
    def publish_submitted(self, request, queryset):
        count = 0
        for listing in queryset:
            try:
                listing.moderate(request.user, Listing.Status.PUBLISHED, "Published in Django admin.")
                count += 1
            except ValidationError as exc:
                self.message_user(request, f"{listing}: {exc}", level=messages.ERROR)
        self.message_user(request, f"Published {count} listing(s).")

    @admin.action(description="Reject selected submitted listings")
    def reject_submitted(self, request, queryset):
        count = 0
        for listing in queryset:
            try:
                listing.moderate(request.user, Listing.Status.REJECTED, "Rejected in Django admin.")
                count += 1
            except ValidationError as exc:
                self.message_user(request, f"{listing}: {exc}", level=messages.ERROR)
        self.message_user(request, f"Rejected {count} listing(s).")

    @admin.action(description="Remove selected listings")
    def remove_listings(self, request, queryset):
        count = 0
        for listing in queryset:
            try:
                listing.moderate(request.user, Listing.Status.REMOVED, "Removed in Django admin.")
                count += 1
            except ValidationError as exc:
                self.message_user(request, f"{listing}: {exc}", level=messages.ERROR)
        self.message_user(request, f"Removed {count} listing(s).")

    @admin.action(description="Pause selected listings")
    def pause_listings(self, request, queryset):
        count = 0
        for listing in queryset:
            try:
                listing.moderate(request.user, Listing.Status.PAUSED, "Paused in Django admin.")
                count += 1
            except ValidationError as exc:
                self.message_user(request, f"{listing}: {exc}", level=messages.ERROR)
        self.message_user(request, f"Paused {count} listing(s).")


@admin.register(ListingAvailabilityConfirmation)
class ListingAvailabilityConfirmationAdmin(ModelAdmin):
    list_display = ("listing", "confirmed_by", "is_available", "confirmed_at")
    list_filter = ("is_available", "confirmed_at")
    search_fields = ("listing__headline", "confirmed_by__username")
    readonly_fields = ("listing", "confirmed_by", "is_available", "note", "confirmed_at")

@admin.register(ListingCharge)
class ListingChargeAdmin(ModelAdmin):
    list_display = ("listing", "charge_type", "amount", "currency", "payer", "frequency", "is_required")
    list_filter = ("charge_type", "payer", "frequency", "is_required", "currency")
    search_fields = ("listing__headline", "listing__property__title", "description")
    readonly_fields = ("created_by", "created_at", "updated_at")

@admin.register(PractitionerLicense)
class PractitionerLicenseAdmin(ModelAdmin):
    list_display = ("profile", "license_number", "license_type", "status", "valid_until", "source_checked_at", "reviewed_by")
    list_filter = ("status", "license_type", "valid_until")
    search_fields = ("profile__username", "profile__email", "license_number")
    readonly_fields = ("profile", "status", "reviewed_by", "reviewed_at", "source_checked_at", "review_note")


from .models import PropertySubmission, EvidenceDocument


@admin.register(PropertySubmission)
class PropertySubmissionAdmin(ModelAdmin):
    list_display = ("title", "submitted_by", "property_type", "region", "city", "status", "created_at", "reviewed_by")
    list_filter = ("status", "property_type", "region", "created_at")
    search_fields = ("title", "submitted_by__username", "submitted_by__email", "city")
    readonly_fields = ("submitted_by", "created_at", "updated_at", "status", "created_property", "evidence_document", "reviewed_by", "reviewed_at", "review_note")
    actions = ("approve_submissions", "reject_submissions")

    @admin.action(description="Approve selected property submissions and verify ownership")
    def approve_submissions(self, request, queryset):
        count = 0
        for submission in queryset:
            try:
                submission.review(request.user, PropertySubmission.Status.APPROVED, "Evidence reviewed in admin.")
                count += 1
            except ValidationError as exc:
                self.message_user(request, f"{submission}: {exc}", level=messages.ERROR)
        self.message_user(request, f"Approved {count} property submission(s).")

    @admin.action(description="Reject selected property submissions")
    def reject_submissions(self, request, queryset):
        count = 0
        for submission in queryset:
            try:
                submission.review(request.user, PropertySubmission.Status.REJECTED, "Rejected in admin.")
                count += 1
            except ValidationError as exc:
                self.message_user(request, f"{submission}: {exc}", level=messages.ERROR)
        self.message_user(request, f"Rejected {count} property submission(s).")


@admin.register(EvidenceDocument)
class EvidenceDocumentAdmin(ModelAdmin):
    list_display = ("id", "uploader", "document_type", "original_filename", "file_size", "created_at")
    list_filter = ("document_type", "created_at")
    search_fields = ("original_filename", "uploader__username", "uploader__email", "sha256")
    readonly_fields = ("uploader", "document_type", "original_filename", "file_size", "sha256", "created_at", "download_endpoint")
    fields = readonly_fields

    def download_endpoint(self, obj):
        return f"/api/property/evidence/{obj.pk}/download/"
    download_endpoint.short_description = "Private authenticated download endpoint"


@admin.register(ListingPhoto)
class ListingPhotoAdmin(ModelAdmin):
    list_display = ("listing", "uploaded_by", "alt_text", "display_order", "is_primary", "created_at")
    list_filter = ("is_primary", "created_at")
    search_fields = ("listing__headline", "listing__property__title", "uploaded_by__username", "alt_text")
    readonly_fields = ("listing", "uploaded_by", "alt_text", "display_order", "is_primary", "created_at")
    fields = readonly_fields
