# Dwellora full-system QA review — 2026-11-29

## Scope and execution limits

This review covers the current `master` source, the frontend route/API wiring, Django URL configuration and reservation/listing authorization paths, and the latest GitHub Actions run.

A local clone and interactive server session could not be started in this execution environment: outbound DNS/network access to GitHub is unavailable from the local shell. Therefore this is **repository/source QA plus CI verification**, not a live browser walkthrough. Live visual testing, manual role sessions, and end-to-end interaction remain outstanding.

## Verified CI baseline

Latest master workflow run: [46310380140](https://github.com/deepmimi34-spec/Dwellora/actions/runs/46310380140)

- Backend job: passed.
- Django system checks: passed.
- Migration-state check: passed.
- Backend test suite: **214 tests passed**.
- Frontend TypeScript/Vite production build: passed.

## Defect fixed in this QA branch

### QA-01 — Listing detail drawer called a nonexistent API route (high)

**User impact:** Clicking “View listing details” on a public listing would open the drawer, but its API request used `GET /api/property/listings/{id}/`. The mounted URL is `GET /api/property/listings/public/{id}/`, so the drawer would return 404 and display an error instead of the listing information.

**Fix:** Updated `ListingDetails.tsx` to call the mounted public detail endpoint.

**Validation:** Source-level URL comparison. The frontend build/CI must be rerun on this branch before the fix is considered verified.

## Remaining findings

### QA-02 — Provider controls are shown to every signed-in account (medium, UX)

Explore renders “Provider inbox”, “Manage inventory”, and “Availability calendar” for every authenticated user, without checking whether they have provider/listing-management access. The server correctly applies authorization, but ordinary customers can enter these screens and encounter permission errors or empty states. Improve role-aware visibility and a clear provider onboarding path.

### QA-03 — No complete lister/listing creation workflow in the active React UI (high, product completeness)

The backend contains ownership claim, practitioner licence, listing authorization, draft listing, cost disclosure, submission and staff moderation routes. The current React UI does not expose this workflow as a connected lister journey. The existing legacy workspace is generic and does not implement this marketplace listing workflow. A provider cannot go from account creation to verified listing submission and inventory setup through the UI.

### QA-04 — Listing cards have placeholder artwork, not property media (medium, UX/trust)

Explore uses a generated CSS/monogram artwork block rather than listing photos. Property discovery is image-led; this reduces useful comparison and confidence. Media upload, moderation, storage and responsive image delivery need a proper implementation before marketplace launch.

### QA-05 — Generic workspace is not role-oriented (medium, UX)

The authenticated workspace is a generic record table/editor. It is not yet a clear guest/customer, provider, or staff dashboard. The reservation/provider workflows are accessible from Explore but are disconnected from the account workspace navigation and require a more coherent role-based information architecture.

### QA-06 — Manual end-to-end validation still required (release gate)

Test with distinct accounts:
- Guest: search/filter, listing details, date validation, availability, hold, confirm/cancel, reservation details, messaging, read receipts, notifications.
- Provider: listing ownership/authorization, inventory category/resource setup, calendar blocks, reservation inbox, reject/cancel, messages.
- Staff: concealed admin route, staff login, MFA enrolment/verification, lockout, recovery codes, CMS, listing moderation, feedback triage.
- Responsive/mobile: navigation, date controls, listing details, reservation drawer, chat, provider calendar.
- Network/error paths: API unavailable, expired JWT, refresh failure, stale holds, invalid forms, forbidden endpoints, empty/loading states.

## Recommendation

Do not treat the current product as ready for public marketplace launch. CI is strong for backend logic and frontend compilation, but the lister onboarding/creation journey, media presentation, role-based UX, and live browser validation are still incomplete. Continue in small PRs, run CI after each change, and leave PRs unmerged until explicitly approved.
