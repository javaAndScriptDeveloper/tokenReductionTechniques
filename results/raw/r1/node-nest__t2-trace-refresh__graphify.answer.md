**A used refresh token can't be replayed. A stolen token that hasn't been used yet can, and whoever uses it first takes over the session.** Replaying an old token returns 401 but doesn't revoke the session, so theft goes undetected.

I read this from the code and the installed TypeORM; I didn't run requests or tests, and I changed nothing.

## `POST /api/v1/auth/refresh`

**1. Guard and strategy.** `AuthController.refresh()` (`src/auth/auth.controller.ts:125`) is protected by `AuthGuard('jwt-refresh')`, which runs `JwtRefreshStrategy`:
- It reads the token from `Authorization: Bearer`.
- It verifies the signature with `auth.refreshSecret` (HS256 only) and checks expiry.
- `validate()` only requires `sessionId` in the payload and doesn't touch the database.

The controller passes `{ sessionId, hash }` to `AuthService.refreshToken()` (`src/auth/auth.service.ts:524`).

**2. Lookup and rotation in one step.** The service generates a new random value (SHA-256 of a random string) and calls `SessionService.updateByHash({ id, hash: oldHash }, { hash: newHash })`:
- **Postgres** (`SessionRelationalRepository`): `UPDATE ... WHERE id AND hash`. If no row is affected it returns `null`, otherwise it re-reads the session.
- **Mongo** (`SessionDocumentRepository`): `findOneAndUpdate({ _id, hash }, { hash }, { new: true })`.

A `null` result gives 401. The compare-and-swap is atomic, so of two concurrent requests with the same token only one succeeds.

**3. User check.** `usersService.findById(session.user.id)` must return a user with a role, else 401. The role is re-read on every refresh, but **user status isn't checked**.

**4. New tokens.** `getTokensData()` signs two JWTs:

| Token | Payload | Secret | Lifetime in the example env |
|---|---|---|---|
| Access | `id`, `role`, `sessionId` | `auth.secret` | 15m |
| Refresh | `sessionId`, `hash` | `auth.refreshSecret` | 30d |

The response is `{ token, refreshToken, tokenExpires }`.

## What is stored
A session holds `id`, `user`, `hash`, `createdAt`, `updatedAt` and `deletedAt`. The refresh token itself isn't stored. `hash` is a random version marker, not a digest of the token, and is kept as is.

Login (`validateLogin()`; social login also goes through `SessionService.create`) creates the session with its first `hash`. Each refresh replaces `hash` and `updatedAt`, while the session `id` stays the same.

## Logout and revocation
`POST /auth/logout` uses `AuthGuard('jwt')` (the **access** token) and calls `AuthService.logout()`, then `SessionService.deleteById()`. This is a soft delete in Postgres and a hard delete in Mongo.

- **Refresh stops working.** In Postgres, the `UPDATE` can still match a soft-deleted row, but the re-read excludes it, so the result is still 401.
- **Access tokens keep working** until they expire, because `JwtStrategy` never checks the session.

Other revocation paths:
- `DELETE /auth/sessions/:id` removes one of your own sessions.
- Password reset removes all sessions.
- Password change through `PATCH /auth/me` removes all sessions except the current one.

## Security findings
1. **No reuse detection.** If an attacker refreshes first, the real user gets 401, while the attacker keeps a working chain. A mismatched `hash` on a live session should revoke that session.
2. **No absolute session lifetime.** Each refresh issues a new refresh token with a full expiry, so a stolen chain lasts as long as it's refreshed in time.
3. **Password change can keep the attacker in.** A stolen chain shares the victim's `sessionId`. If the victim changes their password from that session while their access token is still valid, that session is the one preserved. Logging out, or logging in again and then revoking the old session, does end it.
4. **Account deletion leaves sessions behind.** `softDelete()` doesn't remove them. No new tokens are issued, but from the code I expect Postgres to return 500 rather than 401 (`session.user` is missing), and Mongo to return 401.
5. **No rate limiting in the app.** I found no throttler or global guard; a proxy in front of it could still provide one.