from io import BytesIO
from pathlib import Path
from django.urls import reverse

from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError
from rest_framework import serializers

from .listing_models import ListingPhoto


MAX_PHOTO_SIZE = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
FORMAT_BY_EXTENSION = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}


class ListingPhotoReadSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()

    def get_image_url(self, obj):
        return reverse("listing-photo-image", kwargs={"pk": obj.pk}) if obj.image and obj.image.name else None

    class Meta:
        model = ListingPhoto
        fields = ("id", "alt_text", "display_order", "is_primary", "image_url", "created_at")


class ListingPhotoUploadSerializer(serializers.ModelSerializer):
    image = serializers.FileField(write_only=True)
    uploaded_by = serializers.PrimaryKeyRelatedField(read_only=True)
    listing = serializers.PrimaryKeyRelatedField(read_only=True)

    class Meta:
        model = ListingPhoto
        fields = ("id", "listing", "uploaded_by", "image", "alt_text", "display_order", "is_primary", "created_at")
        read_only_fields = ("id", "listing", "uploaded_by", "created_at")

    def validate_image(self, uploaded):
        extension = Path(uploaded.name.replace("\\", "/")).suffix.lower()
        if extension not in ALLOWED_IMAGE_EXTENSIONS:
            raise serializers.ValidationError("Only JPEG, PNG and WebP property images are accepted.")
        if uploaded.size > MAX_PHOTO_SIZE:
            raise serializers.ValidationError("Property photo exceeds the 5 MB limit.")

        uploaded.seek(0)
        try:
            image = Image.open(uploaded)
            detected_format = image.format
            width, height = image.size
            if width <= 0 or height <= 0 or width * height > MAX_IMAGE_PIXELS:
                raise serializers.ValidationError("Image dimensions exceed the 20-megapixel limit.")
            image.verify()
            uploaded.seek(0)
            image = Image.open(uploaded)
            image = ImageOps.exif_transpose(image)
            if detected_format == "JPEG":
                image = image.convert("RGB")
            elif detected_format == "PNG":
                image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
            elif detected_format == "WEBP":
                image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
            else:
                raise serializers.ValidationError("Only JPEG, PNG and WebP property images are accepted.")
            if FORMAT_BY_EXTENSION[extension] != detected_format:
                raise serializers.ValidationError("Image content does not match its file extension.")

            # Rebuild from pixels so EXIF, GPS and ancillary metadata are not copied.
            clean_image = Image.frombytes(image.mode, image.size, image.tobytes())
            output = BytesIO()
            save_options = {"optimize": True}
            if detected_format in ("JPEG", "WEBP"):
                save_options["quality"] = 88
            clean_image.save(output, format=detected_format, **save_options)
            cleaned = output.getvalue()
            if len(cleaned) > MAX_PHOTO_SIZE:
                raise serializers.ValidationError("Processed image exceeds the 5 MB limit.")
            return ContentFile(cleaned, name=f"property-photo{extension}")
        except serializers.ValidationError:
            raise
        except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
            raise serializers.ValidationError("The uploaded file is not a valid supported image.")
        finally:
            uploaded.seek(0)
