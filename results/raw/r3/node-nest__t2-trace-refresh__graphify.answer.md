**Yes, but only if the thief uses the token before its owner does.** A refresh token that has already been used gets a 401 on replay. However, the replay does not revoke the session. A thief who refreshes first gets a working session, and the real user is the one rejected.

## `POST /api/v1/auth/refresh`

**1. Guard and strategy.** `AuthController.refresh()` (`src/auth/auth.controller.ts:125`) is protected by `AuthGuard('jwt-refresh')`, which runs `JwtRefreshStrategy`:
- It reads the token from `Authorization: Bearer`.
- It verifies the HS256 signature with `AUTH_REFRESH_SECRET`, and passport-jwt rejects expired tokens.
- `validate()` only checks that `payload.sessionId` exists. It does no database lookup.

The token payload is `{ sessionId, hash, iat, exp }`.

**2. Session check and rotation.** `AuthService.refreshToken()` (`src/auth/auth.service.ts:524`) generates a new value, `sha256(randomStringGenerator())`. It then calls `SessionService.updateByHash({id, hash: oldHash}, {hash: newHash})`. Matching and replacing happen in one conditional update, so there is no separate read and write:
- **PostgreSQL** (`SessionRelationalRepository`): `update()` where `id` and `hash` match. If no row is affected it returns `null`, otherwise it re-reads the row with `findOne`.
- **MongoDB** (`SessionDocumentRepository`): `findOneAndUpdate({_id, hash})`.

A `null` result gives `UnauthorizedException`. With two concurrent requests carrying the same token, only one can match.

**3. User check.** `UsersService.findById(session.user.id)` must return a user with a role, otherwise 401. User status is not checked. The hash has already been rotated by this point.

**4. New tokens.** `AuthService.getTokensData()` signs two JWTs:

| Token | Payload | Secret | Lifetime in env examples |
|---|---|---|---|
| Access | `id`, `role`, `sessionId` | `AUTH_JWT_SECRET` | 15m |
| Refresh | `sessionId`, `hash` | `AUTH_REFRESH_SECRET` | 30d |

The response is `{ token, refreshToken, tokenExpires }`. The role is re-read from the database, so role changes apply at the next refresh.

## What is stored

A session row holds `id`, `user`, `hash`, `createdAt`, `updatedAt` and `deletedAt`. Neither JWT is stored. `hash` is a random value, not a digest of the token.

On each refresh, `hash` changes (and `updatedAt` should move with it). The session `id` stays the same. Login (`validateLogin`, `validateSocialLogin`) creates the session with its first hash.

## Logout and other revocation

`POST /auth/logout` uses `AuthGuard('jwt')`, so it takes the **access** token. It calls `AuthService.logout()`, then `SessionService.deleteById()`.

- **PostgreSQL:** this is a soft delete. TypeORM's `update()` does not filter on `deletedAt` (I checked `QueryBuilder.js`). A refresh with a logged-out token therefore still rotates the hash on the dead row. The following `findOne` excludes soft-deleted rows, so the request still gets 401. It is safe, but only because of that second read.
- **MongoDB:** the session is hard-deleted.

`JwtStrategy` never looks up the session, so an **access token keeps working after logout until it expires**.

Other ways sessions are removed:
- `DELETE /auth/sessions/:id` removes one of the caller's own sessions.
- A password change removes all other sessions.
- A password reset removes all sessions.

## Stolen-token risks

1. **No reuse detection.** A stale hash just returns 401. Nothing flags it or revokes the session.
2. **A thief who goes first keeps access.** Every refresh issues a new 30-day token and I found no absolute session lifetime, so they can continue indefinitely.
3. **The victim's recovery is limited.** Their refresh fails, and logging in again creates a new session without ending the stolen one. They have to revoke it from the sessions list, or change or reset the password. Logout only helps while their old access token is still valid.

**Suggested fixes (not applied):**
- When a validly signed refresh token has a stale hash, delete that session. This needs a grace window or client-side handling, because legitimate concurrent refreshes or retries would also trigger it.
- Add an absolute session lifetime based on `createdAt`.
- Add `deletedAt IS NULL` to the relational `updateByHash` condition.

I also found no rate limiting in `src` or `package.json`.

This comes from reading the code; I ran no tests. `test/user/auth.e2e-spec.ts:239` already expects 401 on a second use of the same token, but I saw no assertion that the session is revoked afterwards.