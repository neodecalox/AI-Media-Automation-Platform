# ADR 0004: Local identity for M1

- Status: Accepted for M1
- Date: 2026-12-26
- Spec: `production.md` FR-CORE-01

## Context

The owner has not chosen an OIDC or managed identity provider. M1 still requires register/login, tenant membership, RBAC, session revocation, and token expiry.

## Decision

1. M1 uses a self-hosted email/password identity until the owner selects an external provider.
2. Passwords are hashed with Argon2id via `argon2-cffi`. Access tokens are JWTs issued with PyJWT. Session rows store only a SHA-256 hash of the token and can be revoked.
3. Human sessions and agent service principals use different credential types. Agent tokens cannot call human dashboard routes.
4. Local and test environments auto-verify email and may return invitation or reset tokens because no mail provider is configured. Other environments keep accounts pending until verification.
5. Platform-admin MFA uses TOTP via `pyotp`. Tenant users may enable MFA; platform-admin login requires it.
6. Tenant isolation is enforced in application queries and with PostgreSQL RLS on memberships, entitlements, projects, assets, and usage events.

## Consequences

- M1 can prove AC-02, AC-03, AC-04, and AC-06 without an external IdP.
- Production identity remains blocked on the owner’s provider choice.
- Invitation and password-reset delivery by email is not implemented.
