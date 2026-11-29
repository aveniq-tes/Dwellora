# Reservation messaging

## Purpose
Provide a private communication channel between a reservation customer and the current authorised manager of the accommodation listing. The channel is scoped to one reservation; it is not a public listing comment system.

## Access rules
- The reservation customer may read and send messages for their own reservation.
- The listing lister or a currently authorised listing delegate may read and send messages.
- Staff retain access through the existing listing-management permission helper.
- Unrelated users receive a not-found response so reservation identifiers cannot be used to enumerate private conversations.

## Data and integrity
- Every message belongs to one reservation and records its authenticated sender and creation timestamp.
- Message bodies are trimmed, required, and limited to 4,000 characters.
- Message records are append-only; edit and delete operations are not exposed.
- The conversation endpoint returns the oldest 200 messages for the reservation. A cursor-based pagination contract should replace this bounded response before conversations grow beyond that limit.

## API
- `GET /api/booking/reservations/{id}/messages/`
- `POST /api/booking/reservations/{id}/messages/` with `{"body":"..."}`

## Frontend
Guests open the conversation from their reservation detail view. Providers open it from the reservation inbox. The current interface refreshes every 15 seconds and also updates immediately after sending. It does not expose email addresses or phone numbers.

## Future hardening
Before broad production rollout, add abuse reporting, rate limiting, message retention controls, notification preferences, unread counts, and cursor pagination. Real-time WebSocket delivery can be introduced later without changing the reservation-scoped REST contract.
