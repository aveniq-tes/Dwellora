# Accommodation inventory and reservation API

All routes below are mounted under `/api/booking/`. Customer and manager routes require the existing authenticated API session/JWT.

## Public inventory

### `GET listings/{listing_id}/inventory/`

Returns active accommodation types and active resources for a published rental or short-stay listing. Sale listings and unpublished listings are not bookable.

Each type includes its pricing unit, base price, currency and bookable resources. Resource capacity and inventory mode are descriptive; the server remains authoritative for availability.

## Customer reservation workflow

### `POST reservations/holds/`

Creates a temporary hold. The authenticated user becomes the customer. The API never accepts a client-supplied price or currency.

Request:

```json
{
  "resource_id": 42,
  "start_date": "2027-02-10",
  "end_date": "2027-02-12",
  "quantity": 1,
  "customer_note": "Late arrival"
}
```

A successful response is `201 Created` and includes the server-calculated quote, hold expiry, status and allocation summary. Holds last 15 minutes by default. The service enforces a 1–60 minute bound and rejects overlapping inventory.

Dates use a half-open interval: arrival is included and departure is excluded. A stay ending on 12 February does not conflict with another beginning on 12 February.

### `GET reservations/mine/`

Lists only reservations belonging to the authenticated customer.

### `GET reservations/mine/{reservation_id}/`

Retrieves one reservation belonging to the authenticated customer. Other customers' records return `404`.

### `POST reservations/{reservation_id}/confirm/`

Confirms an unexpired hold owned by the authenticated customer. The server locks and rechecks the allocated resources before confirmation. This endpoint does not collect payment.

### `POST reservations/{reservation_id}/cancel/`

Cancels a held or confirmed reservation. The customer or a currently authorised listing manager may cancel. Cancellation releases the allocation from availability calculations; the reservation record is retained for history.

## Listing-manager workspace

### `GET listings/{listing_id}/reservations/`

Lists reservations for a listing only when the requester is:
- the listing lister;
- a delegate whose listing authorisation is currently approved and valid; or
- a staff user.

Unrelated users receive `403 Forbidden`. Results include customer ID and reservation details for operational handling. Do not expose this response in public listing pages.

## Important behaviour

- The server calculates every reservation quote from the active accommodation type price.
- Temporary holds and confirmed reservations consume inventory.
- Expired holds do not consume inventory, even before the cleanup job marks them as expired.
- Resource row locks and database transactions protect concurrent hold creation on PostgreSQL.
- A hold is not a payment and does not represent money collected.
- Payment gateway integration, refunds, manager acceptance workflows, and notifications are deliberately outside this API stage.
- Legacy `HostelBooking` endpoints remain unchanged and staff-only while legacy data migration is planned separately.


## Provider inventory workspace

These routes require authentication and current listing authority (the listing lister, a currently approved delegate, or staff).

### `GET|POST listings/{listing_id}/inventory/manage/`

GET lists the listing's accommodation categories, including inactive categories and their resources. POST creates a category with a name, description, pricing unit, server-owned base price, currency and active flag. Sale listings cannot receive accommodation inventory.

### `PATCH listings/{listing_id}/inventory/types/{type_id}/`

Updates a category's description, pricing configuration or active state. Existing reservations retain their quoted price and currency snapshot.

### `GET|POST listings/{listing_id}/inventory/types/{type_id}/resources/`

Lists or creates physical inventory under a category. A resource can represent a room, apartment, bed or shared space. Exclusive inventory must have capacity one; capacity-controlled inventory can hold multiple allocations.

### `PATCH listings/{listing_id}/inventory/resources/{resource_id}/`

Updates resource details or disables the resource. Resources are not hard-deleted, preserving historical reservation references.

## Reservation decisions and audit history

### `POST reservations/{reservation_id}/reject/`

The listing owner or current authorised manager may reject an active temporary hold. The request may include a short reason. A rejected hold releases its inventory immediately.

### `GET reservations/{reservation_id}/history/`

Returns the chronological status history to the customer or an authorised listing manager. Each event records the prior status, new status, event type, actor (when applicable), note and timestamp.

History is append-only at the model and admin interface: users cannot edit or delete recorded events. Hold creation, customer confirmation, customer/manager cancellation, manager rejection and automatic expiry all create history events.


## Date-aware public availability

### `GET listings/{listing_id}/availability/?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD&quantity=1`

Returns available quantities for each active accommodation type/resource over the requested date interval, using the same half-open date semantics as reservations. Active unexpired holds and confirmed reservations reduce availability. Expired holds are ignored even before cleanup runs.

The response includes each resource's available quantity, whether the requested quantity can be accommodated, and a server-calculated quote where available. Monthly pricing validates complete calendar-month periods; other fixed pricing units follow the quote service rules. This endpoint is informational: inventory is checked again transactionally when the customer creates a hold.

Required parameters: `start_date`, `end_date`. Optional: `quantity` (defaults to 1).
