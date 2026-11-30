from pathlib import Path
import hashlib
from django.utils.text import get_valid_filename
from rest_framework import serializers
from rest_framework.exceptions import APIException
from django.conf import settings

from .evidence_scanner import scan_uploaded_file, EvidenceInfectedError, EvidenceScannerError

from .models import EvidenceDocument


class EvidenceScanUnavailable(APIException):
    status_code = 503
    default_detail = "Evidence malware scanning is temporarily unavailable."
    default_code = "evidence_scan_unavailable"


MAX_EVIDENCE_SIZE = 10 * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}


class EvidenceDocumentUploadSerializer(serializers.ModelSerializer):
    file = serializers.FileField(write_only=True)
    uploader = serializers.PrimaryKeyRelatedField(read_only=True)
    file_size = serializers.IntegerField(read_only=True)
    sha256 = serializers.CharField(read_only=True)

    class Meta:
        model = EvidenceDocument
        fields = ("id", "document_type", "file", "original_filename", "file_size", "sha256", "uploader", "created_at")
        read_only_fields = ("id", "original_filename", "file_size", "sha256", "uploader", "created_at")

    def validate_file(self, uploaded):
        extension = Path(uploaded.name.replace("\\", "/")).suffix.lower()
        if extension not in ALLOWED_EXTENSIONS:
            raise serializers.ValidationError("Only PDF, JPEG and PNG evidence files are accepted.")
        if uploaded.size > MAX_EVIDENCE_SIZE:
            raise serializers.ValidationError("Evidence file exceeds the 10 MB limit.")
        header = uploaded.read(8)
        uploaded.seek(0)
        signatures = {
            ".pdf": header.startswith(b"%PDF-"),
            ".jpg": header.startswith(b"\xff\xd8\xff"),
            ".jpeg": header.startswith(b"\xff\xd8\xff"),
            ".png": header.startswith(b"\x89PNG\r\n\x1a\n"),
        }
        if not signatures.get(extension, False):
            raise serializers.ValidationError("File content does not match the allowed file type.")
        return uploaded

    def create(self, validated_data):
        uploaded = validated_data.pop("file")
        if settings.EVIDENCE_SCAN_ENABLED:
            try:
                scan_uploaded_file(uploaded)
            except EvidenceInfectedError as exc:
                raise serializers.ValidationError({"file": str(exc)}) from exc
            except EvidenceScannerError as exc:
                raise EvidenceScanUnavailable() from exc
        uploader = validated_data.pop("uploader", self.context["request"].user)
        digest = hashlib.sha256()
        for chunk in uploaded.chunks():
            digest.update(chunk)
        uploaded.seek(0)
        clean_name = get_valid_filename(Path(uploaded.name.replace("\\", "/")).name)[:255]
        return EvidenceDocument.objects.create(
            uploader=uploader,
            original_filename=clean_name,
            file=uploaded,
            file_size=uploaded.size,
            sha256=digest.hexdigest(),
            **validated_data,
        )


class EvidenceDocumentMetadataSerializer(serializers.ModelSerializer):
    class Meta:
        model = EvidenceDocument
        fields = ("id", "document_type", "original_filename", "file_size", "sha256", "created_at")
