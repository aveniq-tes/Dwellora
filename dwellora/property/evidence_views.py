from django.http import FileResponse
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions
from rest_framework.throttling import UserRateThrottle
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import EvidenceDocument
from .evidence_serializers import EvidenceDocumentUploadSerializer, EvidenceDocumentMetadataSerializer
from .upload_throttles import EvidenceUploadThrottle


class EvidenceDocumentListCreate(generics.ListCreateAPIView):
    throttle_scope = "evidence_upload"
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [UserRateThrottle, EvidenceUploadThrottle]
    serializer_class = EvidenceDocumentUploadSerializer

    def get_queryset(self):
        return EvidenceDocument.objects.filter(uploader=self.request.user).order_by("-created_at")

    def perform_create(self, serializer):
        serializer.save(uploader=self.request.user)


class EvidenceDocumentDownload(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        document = get_object_or_404(EvidenceDocument, pk=pk)
        if document.uploader_id != request.user.pk and not request.user.is_staff:
            raise PermissionDenied("You do not have access to this evidence document.")
        response = FileResponse(
            document.file.open("rb"),
            as_attachment=True,
            filename=document.original_filename,
            content_type="application/octet-stream",
        )
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        return response


class EvidenceDocumentMetadata(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        document = get_object_or_404(EvidenceDocument, pk=pk)
        if document.uploader_id != request.user.pk and not request.user.is_staff:
            raise PermissionDenied("You do not have access to this evidence document.")
        return Response(EvidenceDocumentMetadataSerializer(document).data)
