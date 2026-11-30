from rest_framework import serializers
from .models import PropertySubmission, EvidenceDocument


class PropertySubmissionSerializer(serializers.ModelSerializer):
    submitted_by = serializers.PrimaryKeyRelatedField(read_only=True)
    created_property = serializers.PrimaryKeyRelatedField(read_only=True)
    evidence_document = serializers.PrimaryKeyRelatedField(queryset=EvidenceDocument.objects.all(), required=True)
    status = serializers.CharField(read_only=True)
    reviewed_by = serializers.PrimaryKeyRelatedField(read_only=True)
    reviewed_at = serializers.DateTimeField(read_only=True)
    review_note = serializers.SerializerMethodField()

    def get_review_note(self, obj):
        request = self.context.get("request")
        return obj.review_note if request and request.user.is_staff else None

    class Meta:
        model = PropertySubmission
        fields = (
            "id", "submitted_by", "title", "property_type", "region", "city",
            "furnished", "parking", "water_available", "internet_available", "kitchen_available",
            "ownership_type", "evidence_type", "evidence_document", "submitter_note",
            "status", "created_property", "reviewed_by", "reviewed_at", "review_note",
            "created_at", "updated_at",
        )
        read_only_fields = (
            "id", "submitted_by", "status", "created_property", "reviewed_by",
            "reviewed_at", "review_note", "created_at", "updated_at",
        )

    def validate(self, attrs):
        request = self.context["request"]
        document = attrs.get("evidence_document")
        if not document:
            raise serializers.ValidationError({"evidence_document": "Upload ownership evidence before submitting the property."})
        if document.uploader_id != request.user.pk or document.document_type != EvidenceDocument.DocumentType.OWNERSHIP:
            raise serializers.ValidationError({"evidence_document": "Attach your own uploaded ownership evidence document."})
        if PropertySubmission.objects.filter(
            submitted_by=request.user, status=PropertySubmission.Status.SUBMITTED
        ).filter(title__iexact=attrs.get("title", "")).filter(
            region=attrs.get("region")
        ).filter(city__iexact=attrs.get("city", "")).exists():
            raise serializers.ValidationError("You already have a pending submission for this property.")
        return attrs


class PropertySubmissionReviewSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=[
        (PropertySubmission.Status.APPROVED, "Approve"),
        (PropertySubmission.Status.REJECTED, "Reject"),
    ])
    review_note = serializers.CharField(required=False, allow_blank=True, max_length=1000)
