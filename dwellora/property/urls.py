from django.urls import path

from .views import (
    PropertyCreate,
    PropertyDeleteView,
    PropertyDetailView,
    PropertyListView,
    PropertyUpdate,
)
from .intake_views import PropertySubmissionListCreate, PropertySubmissionReview
from .evidence_views import EvidenceDocumentListCreate, EvidenceDocumentDownload, EvidenceDocumentMetadata
from .media_views import ListingPhotoListCreate, ListingPhotoDelete, ListingPhotoImage
from .listing_views import (
    OwnershipClaimCreate,
    OwnershipClaimList,
    OwnershipClaimReview,
    ListingAuthorizationCreate,
    ListingAuthorizationList,
    ListingAuthorizationReview,
    PractitionerLicenseListCreate,
    PractitionerLicenseReview,
    PublicListingList,
    PublicListingDetail,
    MyListingList,
    ListingCreate,
    ListingUpdate,
    ListingDelete,
    ListingSubmit,
    ListingModeration,
    ListingAvailabilityConfirm,
    ListingChargeListCreate,
    ListingChargeUpdate,
    ListingChargeDelete,
)

urlpatterns = [
    # Legacy physical-property catalogue. Creation and mutation remain staff-only.
    path("property/list/", PropertyListView.as_view(), name="property_list"),
    path("property/create/", PropertyCreate.as_view(), name="property_create"),
    path("property/<int:pk>/detail/", PropertyDetailView.as_view(), name="property_detail"),
    path("property/<int:pk>/update/", PropertyUpdate.as_view(), name="property_update"),
    path("property/<int:pk>/delete/", PropertyDeleteView.as_view(), name="property_delete"),

    # Private evidence documents. No public media URLs are generated.
    path("evidence/", EvidenceDocumentListCreate.as_view(), name="property-evidence-list-create"),
    path("evidence/<int:pk>/", EvidenceDocumentMetadata.as_view(), name="property-evidence-detail"),
    path("evidence/<int:pk>/download/", EvidenceDocumentDownload.as_view(), name="property-evidence-download"),

    # Property intake: submitted properties are not canonical/public until staff review.
    path("submissions/", PropertySubmissionListCreate.as_view(), name="property-submission-list-create"),
    path("submissions/<int:pk>/review/", PropertySubmissionReview.as_view(), name="property-submission-review"),

    # Ownership claims and staff review.
    path("ownership/claims/", OwnershipClaimCreate.as_view(), name="ownership_claim_create"),
    path("ownership/claims/mine/", OwnershipClaimList.as_view(), name="ownership_claim_list"),
    path("ownership/claims/<int:pk>/review/", OwnershipClaimReview.as_view(), name="ownership_claim_review"),

    # Practitioner licence records and staff verification.
    path("licenses/", PractitionerLicenseListCreate.as_view(), name="practitioner_license_list_create"),
    path("licenses/<int:pk>/review/", PractitionerLicenseReview.as_view(), name="practitioner_license_review"),

    # Owner-to-agent / manager authority.
    path("authorizations/", ListingAuthorizationCreate.as_view(), name="listing_authorization_create"),
    path("authorizations/mine/", ListingAuthorizationList.as_view(), name="listing_authorization_list"),
    path("authorizations/<int:pk>/review/", ListingAuthorizationReview.as_view(), name="listing_authorization_review"),

    # Listings: private lister workspace and public marketplace.
    path("listings/create/", ListingCreate.as_view(), name="listing_create"),
    path("listings/my/", MyListingList.as_view(), name="my_listings"),
    path("listings/public/", PublicListingList.as_view(), name="public_listings"),
    path("listings/public/<int:pk>/", PublicListingDetail.as_view(), name="public_listing_detail"),
    path("listings/<int:pk>/update/", ListingUpdate.as_view(), name="listing_update"),
    path("listings/<int:pk>/delete/", ListingDelete.as_view(), name="listing_delete"),
    path("listings/<int:pk>/submit/", ListingSubmit.as_view(), name="listing_submit"),
    path("listings/<int:pk>/moderate/", ListingModeration.as_view(), name="listing_moderate"),
    path("listings/<int:pk>/availability/", ListingAvailabilityConfirm.as_view(), name="listing_availability_confirm"),

    # Listing photography and lister-only management while unpublished.
    path("listings/<int:listing_pk>/photos/", ListingPhotoListCreate.as_view(), name="listing-photo-list-create"),
    path("photos/<int:pk>/image/", ListingPhotoImage.as_view(), name="listing-photo-image"),
    path("photos/<int:pk>/", ListingPhotoDelete.as_view(), name="listing-photo-delete"),

    # Itemised charges attached to a lister's draft/rejected listing.
    path("listings/<int:listing_pk>/charges/", ListingChargeListCreate.as_view(), name="listing_charge_list_create"),
    path("charges/<int:pk>/update/", ListingChargeUpdate.as_view(), name="listing_charge_update"),
    path("charges/<int:pk>/delete/", ListingChargeDelete.as_view(), name="listing_charge_delete"),
]
