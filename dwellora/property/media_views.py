from django.http import FileResponse
from pathlib import Path
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import permissions, status
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from .listing_models import Listing, ListingPhoto
from .listing_views import public_listing_queryset
from .media_serializers import ListingPhotoReadSerializer, ListingPhotoUploadSerializer
from .upload_throttles import ListingPhotoUploadThrottle


MAX_PHOTOS_PER_LISTING = 12


class ListingPhotoListCreate(APIView):
    throttle_scope = "listing_photo_upload"
    permission_classes = [permissions.AllowAny]
    throttle_classes = [AnonRateThrottle, UserRateThrottle, ListingPhotoUploadThrottle]

    def get(self, request, listing_pk):
        listing = get_object_or_404(Listing, pk=listing_pk)
        is_owner_or_staff = request.user.is_authenticated and (
            listing.lister_id == request.user.pk or request.user.is_staff
        )
        if not is_owner_or_staff and not public_listing_queryset().filter(pk=listing.pk).exists():
            raise PermissionDenied("Photos are available only for public listings.")
        photos = listing.photos.all()
        return Response(ListingPhotoReadSerializer(photos, many=True, context={"request": request}).data)

    def post(self, request, listing_pk):
        if not request.user.is_authenticated:
            raise PermissionDenied("Sign in to upload property photos.")
        with transaction.atomic():
            listing = get_object_or_404(Listing.objects.select_for_update(), pk=listing_pk)
            if listing.lister_id != request.user.pk and not request.user.is_staff:
                raise PermissionDenied("Only the listing owner can upload photos.")
            if listing.status not in (Listing.Status.DRAFT, Listing.Status.REJECTED):
                return Response({"detail": "Photos can only be uploaded while a listing is a draft or rejected."}, status=status.HTTP_400_BAD_REQUEST)
            if listing.photos.count() >= MAX_PHOTOS_PER_LISTING:
                return Response({"detail": "A listing may have at most 12 photos."}, status=status.HTTP_400_BAD_REQUEST)
            serializer = ListingPhotoUploadSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            primary = serializer.validated_data.get("is_primary", False) or not listing.photos.exists()
            if primary:
                listing.photos.filter(is_primary=True).update(is_primary=False)
            photo = serializer.save(listing=listing, uploaded_by=request.user, is_primary=primary)
        return Response(ListingPhotoReadSerializer(photo, context={"request": request}).data, status=status.HTTP_201_CREATED)


class ListingPhotoDelete(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def delete(self, request, pk):
        with transaction.atomic():
            photo = get_object_or_404(ListingPhoto.objects.select_related("listing"), pk=pk)
            listing = Listing.objects.select_for_update().get(pk=photo.listing_id)
            if listing.lister_id != request.user.pk and not request.user.is_staff:
                raise PermissionDenied("Only the listing owner can delete photos.")
            if listing.status not in (Listing.Status.DRAFT, Listing.Status.REJECTED):
                return Response({"detail": "Published listing photos cannot be changed."}, status=status.HTTP_400_BAD_REQUEST)
            was_primary = photo.is_primary
            photo.delete()
            if was_primary:
                next_photo = listing.photos.order_by("display_order", "created_at", "id").first()
                if next_photo:
                    next_photo.is_primary = True
                    next_photo.save(update_fields=["is_primary"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class ListingPhotoImage(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request, pk):
        photo = get_object_or_404(ListingPhoto.objects.select_related("listing"), pk=pk)
        listing = photo.listing
        owner_or_staff = request.user.is_authenticated and (
            listing.lister_id == request.user.pk or request.user.is_staff
        )
        if not owner_or_staff and not public_listing_queryset().filter(pk=listing.pk).exists():
            raise PermissionDenied("This photo is not publicly available.")

        extension = Path(photo.image.name).suffix.lower()
        content_types = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
        response = FileResponse(photo.image.open("rb"), content_type=content_types.get(extension, "application/octet-stream"))
        response["X-Content-Type-Options"] = "nosniff"
        if owner_or_staff:
            response["Cache-Control"] = "private, no-store"
        else:
            response["Cache-Control"] = "public, max-age=60"
        return response
