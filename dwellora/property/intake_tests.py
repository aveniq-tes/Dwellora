from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Profile
from property.models import Property, PropertySubmission, PropertyOwnership, EvidenceDocument


class PropertySubmissionAPIAndReviewTests(TestCase):
    def tearDown(self):
        for document in EvidenceDocument.objects.all():
            document.delete()

    def setUp(self):
        self.client = APIClient()
        self.user = Profile.objects.create_user(username="intake-user", password="Strong-password-1!")
        self.other = Profile.objects.create_user(username="intake-other", password="Strong-password-1!")
        self.staff = Profile.objects.create_user(username="intake-staff", password="Strong-password-1!", is_staff=True)
        self.url = "/api/property/submissions/"

    def upload_ownership_evidence(self, user=None):
        user = user or self.user
        self.client.force_authenticate(user)
        response = self.client.post("/api/property/evidence/", {
            "document_type": "ownership",
            "file": SimpleUploadedFile("ownership-proof.pdf", b"%PDF-1.7\nPrivate ownership evidence", content_type="application/pdf"),
        }, format="multipart")
        self.assertEqual(response.status_code, 201, response.data)
        return response.data["id"]

    def payload(self, evidence_document=None):
        evidence_document = evidence_document or self.upload_ownership_evidence()
        return {
            "title": "Applicant's Apartment",
            "property_type": "Apartment",
            "region": "Greater Accra",
            "city": "Accra",
            "furnished": True,
            "parking": False,
            "water_available": True,
            "internet_available": True,
            "kitchen_available": True,
            "ownership_type": "individual",
            "evidence_type": "title_document",
            "evidence_document": evidence_document,
            "submitter_note": "Supporting document submitted privately.",
        }

    def test_anonymous_cannot_submit(self):
        response = self.client.post(self.url, {
            "title": "Applicant's Apartment",
            "property_type": "Apartment",
            "region": "Greater Accra",
            "evidence_type": "title_document",
        }, format="json")
        self.assertEqual(response.status_code, 401)

    def test_user_can_submit_and_evidence_is_not_exposed(self):
        self.client.force_authenticate(self.user)
        payload = self.payload()
        response = self.client.post(self.url, payload, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["submitted_by"], self.user.pk)
        self.assertEqual(response.data["status"], PropertySubmission.Status.SUBMITTED)
        self.assertNotIn("evidence_reference", response.data)
        self.assertEqual(response.data["evidence_document"], payload["evidence_document"])
        self.assertEqual(Property.objects.count(), 0)

    def test_submission_requires_uploaded_evidence(self):
        self.client.force_authenticate(self.user)
        response = self.client.post(self.url, {
            "title": "No Evidence Apartment",
            "property_type": "Apartment",
            "region": "Greater Accra",
            "evidence_type": "title_document",
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("evidence_document", response.data)

    def test_submitter_must_own_uploaded_evidence(self):
        other_doc = self.upload_ownership_evidence(self.other)
        self.client.force_authenticate(self.user)
        response = self.client.post(self.url, self.payload(other_doc), format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("evidence_document", response.data)

    def test_pending_submissions_are_private_to_submitter(self):
        self.client.force_authenticate(self.user)
        self.client.post(self.url, self.payload(), format="json")
        self.client.force_authenticate(self.other)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 0)

    def test_staff_can_view_all_submissions_and_approve_atomically(self):
        self.client.force_authenticate(self.user)
        created = self.client.post(self.url, self.payload(), format="json")
        submission_id = created.data["id"]
        document_id = created.data["evidence_document"]
        self.client.force_authenticate(self.staff)
        response = self.client.post(f"{self.url}{submission_id}/review/", {"decision": "approved", "review_note": "Evidence reviewed."}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        property_obj = Property.objects.get(pk=response.data["created_property"])
        ownership = PropertyOwnership.objects.get(property=property_obj, claimant=self.user)
        self.assertEqual(ownership.status, PropertyOwnership.Status.VERIFIED)
        self.assertEqual(ownership.reviewed_by, self.staff)
        self.assertIsNotNone(ownership.reviewed_at)
        self.assertEqual(ownership.evidence_document_id, document_id)
        self.assertEqual(response.data["status"], PropertySubmission.Status.APPROVED)

    def test_nonstaff_cannot_review(self):
        self.client.force_authenticate(self.user)
        created = self.client.post(self.url, self.payload(), format="json")
        self.client.force_authenticate(self.other)
        response = self.client.post(f"{self.url}{created.data['id']}/review/", {"decision": "approved"}, format="json")
        self.assertEqual(response.status_code, 403)

    def test_duplicate_pending_submission_rejected(self):
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.post(self.url, self.payload(), format="json").status_code, 201)
        self.assertEqual(self.client.post(self.url, self.payload(), format="json").status_code, 400)

    def test_only_pending_submissions_can_be_reviewed_once(self):
        self.client.force_authenticate(self.user)
        created = self.client.post(self.url, self.payload(), format="json")
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.post(f"{self.url}{created.data['id']}/review/", {"decision": "rejected"}, format="json").status_code, 200)
        second = self.client.post(f"{self.url}{created.data['id']}/review/", {"decision": "approved"}, format="json")
        self.assertEqual(second.status_code, 400)
        self.assertEqual(Property.objects.count(), 0)

    def test_review_note_not_visible_to_submitter(self):
        document_id = self.upload_ownership_evidence()
        submission = PropertySubmission.objects.create(
            submitted_by=self.user,
            evidence_document_id=document_id,
            title="Rejected Applicant Property",
            property_type="Apartment",
            region="Greater Accra",
            evidence_type="title_document",
            status=PropertySubmission.Status.REJECTED,
            reviewed_by=self.staff,
            reviewed_at=timezone.now(),
            review_note="Internal staff assessment",
        )
        self.client.force_authenticate(self.user)
        response = self.client.get(self.url)
        self.assertIsNone(response.data[0]["review_note"])


class PropertySubmissionToListingWorkflowTests(TestCase):
    def tearDown(self):
        for document in EvidenceDocument.objects.all():
            document.delete()

    def setUp(self):
        self.client = APIClient()
        self.owner = Profile.objects.create_user(username="workflow-owner", password="Strong-password-1!")
        self.staff = Profile.objects.create_user(username="workflow-reviewer", password="Strong-password-1!", is_staff=True)

    def upload_evidence(self):
        response = self.client.post("/api/property/evidence/", {
            "document_type": "ownership",
            "file": SimpleUploadedFile("ownership.pdf", b"%PDF-1.7\nEvidence", content_type="application/pdf"),
        }, format="multipart")
        self.assertEqual(response.status_code, 201, response.data)
        return response.data["id"]

    def test_verified_property_submission_can_become_a_moderated_public_listing(self):
        self.client.force_authenticate(self.owner)
        evidence_id = self.upload_evidence()
        submission = self.client.post("/api/property/submissions/", {
            "title": "Workflow Apartment",
            "property_type": "Apartment",
            "region": "Greater Accra",
            "city": "Accra",
            "evidence_type": "title_document",
            "evidence_document": evidence_id,
            "ownership_type": "individual",
            "submitter_note": "Submitted for verification.",
        }, format="json")
        self.assertEqual(submission.status_code, 201, submission.data)

        self.client.force_authenticate(self.staff)
        approved = self.client.post(f"/api/property/submissions/{submission.data['id']}/review/", {
            "decision": "approved",
            "review_note": "Identity and property evidence reviewed.",
        }, format="json")
        self.assertEqual(approved.status_code, 200, approved.data)
        property_id = approved.data["created_property"]

        self.client.force_authenticate(self.owner)
        listing = self.client.post("/api/property/listings/create/", {
            "property": property_id,
            "offer_type": "rent",
            "headline": "Bright apartment in Accra",
            "description": "Listing submitted through the verified provider workflow.",
            "price": "2400.00",
            "currency": "GHS",
            "billing_period": "month",
            "advance_months": 6,
            "deposit_amount": "0",
            "costs_disclosed": True,
        }, format="json")
        self.assertEqual(listing.status_code, 201, listing.data)
        listing_id = listing.data["id"]
        self.assertEqual(listing.data["status"], "draft")

        confirmed = self.client.post(f"/api/property/listings/{listing_id}/availability/", {
            "is_available": True,
            "note": "Availability confirmed for this week.",
        }, format="json")
        self.assertEqual(confirmed.status_code, 201, confirmed.data)

        submitted = self.client.post(f"/api/property/listings/{listing_id}/submit/", {}, format="json")
        self.assertEqual(submitted.status_code, 200, submitted.data)
        self.assertEqual(submitted.data["status"], "submitted")

        self.client.force_authenticate(self.staff)
        published = self.client.post(f"/api/property/listings/{listing_id}/moderate/", {
            "status": "published",
            "moderation_note": "Listing reviewed and approved.",
        }, format="json")
        self.assertEqual(published.status_code, 200, published.data)
        self.assertEqual(published.data["status"], "published")

        public = self.client.get("/api/property/listings/public/")
        self.assertEqual(public.status_code, 200)
        self.assertIn(listing_id, [item["id"] for item in public.data])
