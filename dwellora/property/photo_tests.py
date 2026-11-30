from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient
from django.utils import timezone
from io import BytesIO
from PIL import Image

from accounts.models import Profile
from property.models import Property
from property.listing_models import PropertyOwnership, Listing, ListingAvailabilityConfirmation, ListingPhoto


class ListingPhotoAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.owner = Profile.objects.create_user(username="photo-owner", password="Strong-password-1!")
        self.other = Profile.objects.create_user(username="photo-other", password="Strong-password-1!")
        self.staff = Profile.objects.create_user(username="photo-staff", password="Strong-password-1!", is_staff=True)
        self.property = Property.objects.create(title="Photo Property", property_type="Apartment", region="Greater Accra", city="Accra")
        PropertyOwnership.objects.create(property=self.property, claimant=self.owner, status=PropertyOwnership.Status.VERIFIED, reviewed_by=self.staff, reviewed_at=timezone.now())
        self.listing = Listing.objects.create(property=self.property, lister=self.owner, offer_type="rent", headline="Photo listing", price="2000.00", currency="GHS", billing_period="month", costs_disclosed=True)
        self.url = f"/api/property/listings/{self.listing.pk}/photos/"

    def tearDown(self):
        for photo in ListingPhoto.objects.all():
            photo.delete()

    def image(self, filename="photo.jpg", content=None):
        if content is None:
            stream = BytesIO()
            Image.new("RGB", (8, 8), (120, 160, 200)).save(stream, format="JPEG")
            content = stream.getvalue()
        return SimpleUploadedFile(filename, content, content_type="image/jpeg")

    def test_owner_can_upload_photo_and_first_photo_is_primary(self):
        self.client.force_authenticate(self.owner)
        response = self.client.post(self.url, {"image": self.image(), "alt_text": "Front of apartment"}, format="multipart")
        self.assertEqual(response.status_code, 201, response.data)
        photo = ListingPhoto.objects.get(pk=response.data["id"])
        self.assertTrue(photo.is_primary)
        self.assertTrue(response.data["image_url"])
        with self.assertRaises(ValueError):
            photo.image.url
        downloaded = self.client.get(response.data["image_url"])
        self.assertEqual(downloaded.status_code, 200)
        self.assertEqual(downloaded["Content-Type"], "image/jpeg")
        self.assertEqual(downloaded["Cache-Control"], "private, no-store")

    def test_other_user_cannot_upload_or_delete(self):
        self.client.force_authenticate(self.other)
        upload = self.client.post(self.url, {"image": self.image()}, format="multipart")
        self.assertEqual(upload.status_code, 403)
        photo = ListingPhoto.objects.create(listing=self.listing, uploaded_by=self.owner, image=self.image(), is_primary=True)
        delete = self.client.delete(f"/api/property/photos/{photo.pk}/")
        self.assertEqual(delete.status_code, 403)

    def test_invalid_extension_and_signature_rejected(self):
        self.client.force_authenticate(self.owner)
        bad_extension = self.client.post(self.url, {"image": self.image("file.gif", b"GIF89a")}, format="multipart")
        self.assertEqual(bad_extension.status_code, 400)
        bad_signature = self.client.post(self.url, {"image": self.image("fake.jpg", b"not an image")}, format="multipart")
        self.assertEqual(bad_signature.status_code, 400)

    def test_unpublished_photos_are_private(self):
        self.client.force_authenticate(self.other)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 403)
        self.client.force_authenticate(self.owner)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)

    def test_upload_strips_exif_metadata(self):
        self.client.force_authenticate(self.owner)
        stream = BytesIO()
        exif = Image.Exif()
        exif[270] = "Sensitive original metadata"
        Image.new("RGB", (8, 8), (80, 120, 160)).save(stream, format="JPEG", exif=exif)
        response = self.client.post(self.url, {
            "image": SimpleUploadedFile("metadata.jpg", stream.getvalue(), content_type="image/jpeg"),
        }, format="multipart")
        self.assertEqual(response.status_code, 201, response.data)
        photo = ListingPhoto.objects.get(pk=response.data["id"])
        with photo.image.open("rb") as stored:
            processed = Image.open(stored)
            self.assertEqual(processed.getexif(), {})

    def test_public_listing_returns_photo_url_after_publish(self):
        self.client.force_authenticate(self.owner)
        uploaded = self.client.post(self.url, {"image": self.image(), "alt_text": "Exterior"}, format="multipart")
        self.assertEqual(uploaded.status_code, 201, uploaded.data)
        ListingAvailabilityConfirmation.objects.create(listing=self.listing, confirmed_by=self.owner, is_available=True)
        self.listing.submit_for_review()
        self.listing.moderate(self.staff, Listing.Status.PUBLISHED, "Approved")
        public = self.client.get("/api/property/listings/public/")
        self.assertEqual(public.status_code, 200)
        item = next(item for item in public.data if item["id"] == self.listing.pk)
        self.assertEqual(len(item["photos"]), 1)
        self.assertTrue(item["photos"][0]["image_url"])
        self.client.force_authenticate(None)
        public_image = self.client.get(item["photos"][0]["image_url"])
        self.assertEqual(public_image.status_code, 200)
        self.assertEqual(public_image["Cache-Control"], "public, max-age=60")

    def test_photo_delete_promotes_next_primary(self):
        self.client.force_authenticate(self.owner)
        first = self.client.post(self.url, {"image": self.image(), "alt_text": "First"}, format="multipart")
        second = self.client.post(self.url, {"image": self.image("second.jpg"), "alt_text": "Second"}, format="multipart")
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 201)
        self.client.delete(f"/api/property/photos/{first.data['id']}/")
        remaining = ListingPhoto.objects.get(pk=second.data["id"])
        self.assertTrue(remaining.is_primary)
