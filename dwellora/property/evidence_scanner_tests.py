from unittest.mock import patch

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import Profile
from property.models import EvidenceDocument
from property.evidence_scanner import EvidenceInfectedError, EvidenceScannerError


class EvidenceMalwareScanAPITests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = Profile.objects.create_user(username="malware-scan-user", password="Strong-password-1!")
        self.client.force_authenticate(self.user)

    def upload(self):
        return self.client.post("/api/property/evidence/", {
            "document_type": "ownership",
            "file": SimpleUploadedFile("document.pdf", b"%PDF-1.7\nSafe sample", content_type="application/pdf"),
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


class ClamAVProtocolTests(TestCase):
    @patch("property.evidence_scanner.socket.create_connection")
    def test_instream_protocol_transmits_file_chunks_and_accepts_clean_result(self, connect):
        from property.evidence_scanner import scan_uploaded_file
        from unittest.mock import MagicMock
        sock = MagicMock()
        sock.__enter__.return_value = sock
        sock.recv.side_effect = [b"stream: OK\0"]
        connect.return_value = sock
        uploaded = SimpleUploadedFile("payload.pdf", b"%PDF-data")
        self.assertTrue(scan_uploaded_file(uploaded))
        sent = b"".join(call.args[0] for call in sock.sendall.call_args_list)
        self.assertIn(b"zINSTREAM\0", sent)
        self.assertIn(b"%PDF-data", sent)
        self.assertTrue(sent.endswith(b"\0\0\0\0"))

    @patch("property.evidence_scanner.socket.create_connection")
    def test_infected_protocol_response_raises(self, connect):
        from property.evidence_scanner import scan_uploaded_file
        from unittest.mock import MagicMock
        sock = MagicMock()
        sock.__enter__.return_value = sock
        sock.recv.side_effect = [b"stream: Eicar-Test-Signature FOUND\0"]
        connect.return_value = sock
        with self.assertRaises(EvidenceInfectedError):
            scan_uploaded_file(SimpleUploadedFile("payload.pdf", b"%PDF-data"))
