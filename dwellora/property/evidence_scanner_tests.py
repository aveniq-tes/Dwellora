from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import Profile
from property.models import EvidenceDocument
from property.evidence_scanner import EvidenceInfectedError, EvidenceScannerError


class EvidenceMalwareScanAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = Profile.objects.create_user(username="malware-scan-user", password="Strong-password-1!")
        self.client.force_authenticate(self.user)

    def upload(self):
        return self.client.post("/api/property/evidence/", {
            "document_type": "ownership",
            "file": SimpleUploadedFile("document.pdf", b"%PDF-1.7\\nSafe sample", content_type="application/pdf"),
        }, format="multipart")

    @override_settings(EVIDENCE_SCAN_ENABLED=True)
    @patch("property.evidence_serializers.scan_uploaded_file", return_value=True)
    def test_clean_upload_scanned_and_saved(self, scan):
        response = self.upload()
        self.assertEqual(response.status_code, 201, response.data)
        scan.assert_called_once()
        self.assertEqual(EvidenceDocument.objects.count(), 1)

    @override_settings(EVIDENCE_SCAN_ENABLED=True)
    @patch("property.evidence_serializers.scan_uploaded_file", side_effect=EvidenceInfectedError("infected"))
    def test_detected_malware_rejected_without_storage(self, scan):
        response = self.upload()
        self.assertEqual(response.status_code, 400)
        self.assertEqual(EvidenceDocument.objects.count(), 0)

    @override_settings(EVIDENCE_SCAN_ENABLED=True)
    @patch("property.evidence_serializers.scan_uploaded_file", side_effect=EvidenceScannerError("scanner down"))
    def test_scanner_failure_fails_closed_with_service_unavailable(self, scan):
        response = self.upload()
        self.assertEqual(response.status_code, 503)
        self.assertEqual(EvidenceDocument.objects.count(), 0)

    @override_settings(EVIDENCE_SCAN_ENABLED=False)
    @patch("property.evidence_serializers.scan_uploaded_file")
    def test_development_scanning_disabled_skips_scanner(self, scan):
        response = self.upload()
        self.assertEqual(response.status_code, 201, response.data)
        scan.assert_not_called()
