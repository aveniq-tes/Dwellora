from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import Profile
from property.models import EvidenceDocument


class PrivateEvidenceAPITests(TestCase):
    def tearDown(self):
        for document in EvidenceDocument.objects.all():
            document.delete()

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.owner = Profile.objects.create_user(username="evidence-owner", password="Strong-password-1!")
        self.other = Profile.objects.create_user(username="evidence-other", password="Strong-password-1!")
        self.staff = Profile.objects.create_user(username="evidence-staff", password="Strong-password-1!", is_staff=True)

    def upload(self, user, filename="proof.pdf", content=b"%PDF-1.7\nEvidence"):
        self.client.force_authenticate(user)
        return self.client.post("/api/property/evidence/", {
            "document_type": "ownership",
            "file": SimpleUploadedFile(filename, content, content_type="application/pdf"),
        }, format="multipart")

    def test_upload_is_private_and_returns_metadata_only(self):
        response = self.upload(self.owner)
        self.assertEqual(response.status_code, 201, response.data)
        document = EvidenceDocument.objects.get(pk=response.data["id"])
        self.assertEqual(document.uploader, self.owner)
        self.assertNotIn("file", response.data)
        self.assertNotIn("file_url", response.data)
        self.assertFalse(str(document.file).startswith("http"))
        with self.assertRaises(ValueError):
            document.file.url

    def test_owner_can_download_attachment(self):
        upload = self.upload(self.owner)
        response = self.client.get(f"/api/property/evidence/{upload.data['id']}/download/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Disposition"].split("filename=")[-1].strip('"'), "proof.pdf")
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertEqual(b"".join(response.streaming_content), b"%PDF-1.7\nEvidence")

    def test_other_user_cannot_download(self):
        upload = self.upload(self.owner)
        self.client.force_authenticate(self.other)
        response = self.client.get(f"/api/property/evidence/{upload.data['id']}/download/")
        self.assertEqual(response.status_code, 403)

    def test_staff_can_download_review_evidence(self):
        upload = self.upload(self.owner)
        self.client.force_authenticate(self.staff)
        response = self.client.get(f"/api/property/evidence/{upload.data['id']}/download/")
        self.assertEqual(response.status_code, 200)

    def test_invalid_extension_rejected(self):
        response = self.upload(self.owner, "malware.exe", b"MZ")
        self.assertEqual(response.status_code, 400)

    def test_invalid_file_signature_rejected(self):
        response = self.upload(self.owner, "fake.pdf", b"not a pdf")
        self.assertEqual(response.status_code, 400)

    def test_oversized_file_rejected(self):
        response = self.upload(self.owner, "large.pdf", b"%PDF-" + b"x" * (10 * 1024 * 1024 + 1))
        self.assertEqual(response.status_code, 400)

    def test_anonymous_upload_rejected(self):
        response = self.client.post("/api/property/evidence/", {
            "document_type": "ownership",
            "file": SimpleUploadedFile("proof.pdf", b"%PDF-1.7\n", content_type="application/pdf"),
        }, format="multipart")
        self.assertEqual(response.status_code, 401)
