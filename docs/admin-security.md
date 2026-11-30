# Dwellora admin access security

Dwellora's Django/Unfold admin is an internal operations interface, not a public product page.

## Access model

- The conventional `/admin/` route deliberately returns 404.
- Configure `DJANGO_ADMIN_URL` as a single, long, unguessable path segment. Production startup rejects a missing, short, or placeholder value; do not use the example value in production.
- Only active staff accounts can access the admin.
- Every staff account must enrol an authenticator-app TOTP factor before entering the admin.
- A successful second-factor check authorises the admin session for 15 minutes, after which another code is required.
- TOTP secrets are encrypted at rest using a key derived from `DJANGO_SECRET_KEY`.
- Ten hashed recovery codes are issued once during enrolment. Each code works once.
- Five failed authentication attempts trigger a one-hour lockout, tracked by username and client IP via django-axes.
- Session cookies are HttpOnly and SameSite=Lax; production cookies are Secure.
- Production defaults enforce HTTPS redirects and one-year HSTS (configure carefully before deployment).
- TOTP time-step replay is rejected.

## CMS

The built-in CMS is available within the protected Unfold admin. Content staff should receive only the required Django permissions for pages, navigation, announcements and FAQs; do not grant superuser access merely for CMS duties. CMS page revisions are retained for change history. Review permission assignments regularly.

## Deployment checklist

1. Set a strong, unique `DJANGO_SECRET_KEY` (50+ characters) and keep it stable. Production startup rejects the development placeholder or a short key. Rotating it makes existing encrypted TOTP secrets unreadable; reset and re-enrol staff devices as part of key rotation.
2. Set `DJANGO_ADMIN_URL` to a long random path segment, for example a randomly generated 40+ character value. Keep it in the deployment secret manager; never put the production value in source control or public documentation.
3. Apply migrations: `python manage.py migrate`.
4. Ensure staff accounts have working passwords and are marked active/staff only when authorised.
5. Visit the configured admin route, sign in, then enrol each staff account with an authenticator app. Store the recovery codes in an approved password manager or offline secure store.
6. Configure HTTPS at the deployment edge and verify the configured forwarded-protocol header is trustworthy. Production defaults enable HTTPS redirect and one-year HSTS; confirm the domain is HTTPS-only before rollout. Restrict admin access further at the reverse proxy or VPN where practical.
7. Test that `/admin/` returns 404, anonymous users cannot reach the hidden admin, non-staff users receive 404/403, and staff users cannot reach admin pages before MFA.

## Lost authenticator

An operator with shell access can reset one staff member's factor:

```bash
python manage.py reset_admin_mfa --username STAFF_USERNAME
```

The staff member must then sign in and enrol a new authenticator. This command should be run only by a trusted deployment operator.

## Important limitation

A hidden URL is obscurity, not an authentication control. The actual protections are staff authentication, server-side permissions, mandatory TOTP verification, short verification sessions, recovery-code controls, and deployment-level network restrictions.


## Random admin route generation

Generate a high-entropy path token (for example, with `python -c 'import secrets; print(secrets.token_urlsafe(48))'`) and set it as the deployment secret `DJANGO_ADMIN_URL`. This value must not be committed or logged. `/admin/` remains a 404. The secret path is only an additional discovery barrier; staff login, django-axes throttling, MFA, and Django permissions remain the security controls.
