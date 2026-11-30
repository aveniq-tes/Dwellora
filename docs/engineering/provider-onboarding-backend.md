# Provider onboarding backend

## Current API sequence

All endpoints use the existing JWT or authenticated Django session. The marketplace remains closed until staff review.

1. **Upload private evidence**
   - `POST /api/property/evidence/` multipart: `document_type`, `file`.
   - Allowed: PDF, JPEG and PNG; 10 MB maximum; file signature checked.
   - File stored outside `MEDIA_ROOT` with a random storage name.
   - API returns metadata and a document ID; never a file URL.
2. **Submit a physical property**
   - `POST /api/property/submissions/` with property fields and `evidence_document`.
   - Evidence must be uploaded by the same user and be of ownership-evidence type.
   - `GET` lists only the user's submissions (staff can inspect all).
3. **Staff review**
   - `POST /api/property/submissions/<id>/review/` with `decision=approved|rejected`.
   - Approval is atomic, locks the submission, checks for a matching canonical property, creates the physical property and verified ownership record, and records staff reviewer/time.
   - Rejection creates no physical property. Only submitted records can be reviewed once.
4. **Create an offer**
   - `POST /api/property/listings/create/` requires a verified owner or current approved authority.
   - Lister identity is derived from the authenticated user.
5. **Availability and cost disclosure**
   - Confirm availability: `POST /api/property/listings/<id>/availability/`.
   - Add itemized charges: `POST /api/property/listings/<id>/charges/`.
   - All known fees must be disclosed before submission.
6. **Moderation**
   - Submit: `POST /api/property/listings/<id>/submit/`.
   - Staff moderates: `POST /api/property/listings/<id>/moderate/`.
   - Only published, current-authority, disclosed-cost and recently availability-confirmed listings appear publicly.

## Private evidence access

- `GET /api/property/evidence/<id>/` returns metadata for the uploader or staff.
- `GET /api/property/evidence/<id>/download/` is a private attachment download for the uploader or staff. It sets `Cache-Control: private, no-store` and `X-Content-Type-Options: nosniff`.
- The storage backend intentionally refuses public URL generation.
- Evidence files are ignored by Git and are deleted when their database record is deleted.
- Evidence IDs are linked to submissions, ownership claims, licence records and authorizations.

## Security limits / deployment requirements

- File type and signature checks reduce accidental/mismatched uploads; they are not malware scanning. Add an antivirus scanning/quarantine stage before accepting evidence in production.
- The current private storage is filesystem-backed. Production must configure a durable private volume or private object-storage backend with no public ACL, backup/retention controls, encryption at rest and access logging.
- Evidence is not legally adjudicated automatically. Staff approval records the review decision and does not itself constitute a legal title guarantee.
- No public frontend upload flow has been added yet.

## Tests

The CI suite includes:
- Evidence upload, type/signature/size checks, private metadata and download authorization.
- Submitter isolation and evidence ownership checks.
- Staff-only, one-time review and atomic property/ownership creation.
- End-to-end provider journey through listing draft, availability, submission, staff moderation and public discovery.

## Listing photo API

- Upload: `POST /api/property/listings/<listing_id>/photos/` (lister, draft/rejected listings only).
- List: `GET /api/property/listings/<listing_id>/photos/` (public listings or owner/staff for unpublished listings).
- Image delivery: `GET /api/property/photos/<photo_id>/image/`.
- Delete: `DELETE /api/property/photos/<photo_id>/` (lister, draft/rejected only).
- Maximum 12 photos/listing, 5 MB each. JPEG/PNG/WebP are decoded, dimensions capped at 20 MP, normalized, re-encoded and EXIF/GPS metadata stripped.
- Photo files are private-storage files. Direct storage URL generation is disabled; the image endpoint only serves owners/staff or listings that are currently eligible for public discovery. Public responses are cache-limited to 60 seconds; private responses are no-store.
- The primary photo is unique per listing and the next photo is promoted when it is deleted.
