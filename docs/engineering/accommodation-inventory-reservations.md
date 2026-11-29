# Accommodation Inventory and Reservation Architecture

**Status:** Accepted for implementation planning  
**Branch:** `feat/accommodation-inventory-reservations`  
**Scope:** Core accommodation inventory and reservation domain; payments remain out of scope.

## 1. Context

Dwellora already has a physical `Property` model and a marketplace `Listing` model. It also has legacy accommodation-specific models in `apartments`, `hotels`, and `hostels`, plus a staff-only `HostelBooking` model.

These concepts must not be collapsed into one table:

- A **Property** is the physical place or premises.
- A **Listing** is an offer made available to the marketplace.
- An **Accommodation type** describes a category of rentable inventory (for example, a standard hotel room or a four-person hostel room).
- A **Bookable resource** is the actual inventory item that can be reserved (for example, Room 12, Apartment 3B, or Bed 4 in a shared hostel room).
- A **Reservation** is a customer's time-bounded request/booking for one or more bookable resources.

A property can have many listings; a listing can expose multiple accommodation types; a type can contain multiple physical resources. A listing must not be treated as one room when it represents an entire hotel or hostel.

## 2. Decision

Build a unified accommodation inventory domain while preserving existing models and API contracts during migration.

### Domain ownership

- Keep `Property`, ownership claims, listing authority, and marketplace `Listing` in the existing `property` app.
- Introduce the unified accommodation type and physical bookable resource models in the existing property domain (or a dedicated accommodation app if dependency review shows a cleaner boundary).
- Generalize the `booking` app around customer-owned `Reservation` records and resource allocations.
- Keep legacy `HostelUnit`, `HotelUnit`, `ApartmentUnit`, and `HostelBooking` operational until a tested data migration and compatibility period are complete.

### Core relationships

```text
Property
  └── Listing
       └── AccommodationType
            └── BookableResource (room / apartment / bed)
                 └── ReservationAllocation
                      └── Reservation ── Customer
```

The final relationship may allow an accommodation type to be shared by multiple listings only if ownership and authorization rules are preserved. The first implementation should prefer a single owning property/listing relationship to avoid accidental cross-property inventory exposure.

## 3. Reservation rules

1. A reservation must belong to an authenticated customer. Customer identity is never accepted from an untrusted request body.
2. A reservation must reference an active, published listing and a bookable resource belonging to that listing's property.
3. Start date/time must precede end date/time. Store timestamps as timezone-aware values; use the configured property-local timezone for display and date-based accommodation rules.
4. Reservations use half-open intervals: `[start, end)`. A checkout at 11:00 does not overlap a new check-in at 11:00.
5. Availability must be checked inside a database transaction with row locking where supported. A preflight availability check alone is not sufficient.
6. Confirmed and temporarily held reservations block inventory. Cancelled, rejected, expired, and completed reservations do not block future inventory after their end time.
7. Temporary holds must have an explicit expiry and must stop blocking inventory once expired, even if a cleanup task has not yet run.
8. Reservation status changes must follow explicit allowed transitions and record who performed the transition and when.
9. No payment status or payment-provider fields are introduced in this stage. A reservation can be requested or confirmed according to the business workflow without pretending that money has been collected.
10. Staff-only legacy booking endpoints remain staff-only until customer ownership, object-level permissions, and tests are in place.

## 4. Booking modes

The data model should support these inventory shapes without separate booking engines:

- **Whole resource:** an apartment, house, hotel room, or private hostel room.
- **Capacity-based resource:** a shared hostel room where a reservation consumes one or more places.
- **Bed-level resource:** an individually reservable bed where each bed is a distinct resource.

For the first implementation, choose one explicit inventory mode per resource. Do not allow two customers to reserve the same capacity unit. Capacity-based allocation requires transactional capacity accounting; bed-level inventory can instead use one resource per bed. Avoid a generic quantity field unless overlap and capacity constraints are enforced under concurrent requests.

## 5. Stay periods and pricing

The reservation engine should support:

- Nightly stays (hotel and short-stay accommodation).
- Monthly stays (long-term apartments and rooms).
- Academic-term stays (student accommodation).

The reservation stores the actual start and end dates/times. Pricing rules should be versioned or snapshotted when a reservation is created so later listing-price edits do not rewrite the historical quoted amount. Currency defaults to GHS but remains explicit on every quote/reservation. Do not calculate taxes, payment fees, or commissions in this stage.

## 6. Security and trust

- Customers can view and manage only their own reservations.
- Listers can view reservations for resources they are authorized to manage, but cannot alter customer identity or silently confirm a booking on behalf of the customer.
- Staff permissions must be explicit and audited.
- Public listing responses must not expose private ownership evidence, internal moderation notes, or customer reservation details.
- Reservation creation and state transitions must use serializers/services that enforce model invariants; serializer-only validation is not enough for race-sensitive availability.
- Add database constraints for basic invariants (positive intervals, unique identifiers, valid capacity) and transactional service checks for overlap/capacity rules.
- Preserve the existing ownership, REAC licence, and listing authorization gates. Inventory management does not grant permission to advertise a property.

## 7. Migration strategy

1. Inventory existing schemas, routes, serializers, admin registrations, and test coverage across `apartments`, `hotels`, `hostels`, and `booking`.
2. Add unified models without deleting or renaming legacy tables.
3. Add model/service tests first: relationships, ownership, interval boundaries, overlap, capacity, concurrency, permissions, cancellation, and expiry.
4. Add a data migration only after mapping every legacy unit type and status without losing identifiers or booking history.
5. Add versioned API endpoints for the unified resource and reservation workflows. Keep old endpoints working during the compatibility window.
6. Deprecate legacy endpoints only after usage and data parity are verified.
7. Run the complete existing regression suite and migration checks before merge.

## 8. Implementation sequence

### Stage A — schema and invariants
- Define the unified accommodation type and bookable resource.
- Define reservation and allocation models.
- Add database constraints and indexes.
- Do not add payment processing.

### Stage B — reservation service
- Implement atomic availability checks and reservation creation.
- Implement hold expiry and permitted status transitions.
- Ensure overlapping requests cannot double-book inventory.

### Stage C — API and permissions
- Customer reservation create/list/detail/cancel.
- Lister reservation inbox and controlled status actions.
- Staff audit and dispute visibility.

### Stage D — compatibility and migration
- Map legacy hostel/hotel/apartment inventory.
- Preserve historical booking records.
- Retire legacy flows only after verified parity.

## 9. Acceptance criteria

- Existing property/listing/ownership tests remain green.
- A customer cannot create a reservation for another customer.
- A resource cannot be double-booked for overlapping intervals.
- Adjacent intervals are accepted.
- Expired holds do not block inventory.
- Cancelled reservations release inventory according to policy.
- A lister cannot access unrelated properties' reservations.
- A resource cannot be booked through an unpublished or unauthorized listing.
- Legacy accommodation and booking records remain readable during migration.
- `makemigrations --check --dry-run` reports no uncommitted model changes after migrations are generated.
