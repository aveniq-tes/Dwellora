from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import PropertySubmission
from .intake_serializers import PropertySubmissionSerializer, PropertySubmissionReviewSerializer


class PropertySubmissionListCreate(generics.ListCreateAPIView):
    serializer_class = PropertySubmissionSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        queryset = PropertySubmission.objects.select_related("submitted_by", "reviewed_by", "created_property")
        return queryset if self.request.user.is_staff else queryset.filter(submitted_by=self.request.user)

    def perform_create(self, serializer):
        serializer.save(submitted_by=self.request.user)


class PropertySubmissionReview(APIView):
    permission_classes = [permissions.IsAdminUser]

    def post(self, request, pk):
        submission = get_object_or_404(PropertySubmission, pk=pk)
        serializer = PropertySubmissionReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            submission.review(
                request.user,
                serializer.validated_data["decision"],
                serializer.validated_data.get("review_note", ""),
            )
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages}, status=status.HTTP_400_BAD_REQUEST)
        return Response(PropertySubmissionSerializer(submission, context={"request": request}).data)
