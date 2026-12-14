**Replay answer:** No. Used refresh token gets `401`. But stolen token used *before* the real client uses it works, and the thief keeps the session. No reuse detection.

Based on reading code. App and tests not run.

## Issue (login)
`AuthService.validateLogin` / `validateSocialLogin` (`src/auth/auth.service.ts`):
- `hash = sha256(randomStringGenerator())`
- `SessionService.create({ user, hash })`: one row per login, so multiple devices give independent sessions.
- `getTokensData` signs two JWTs:

| Token | Payload | Secret | TTL (env-example) |
|---|---|---|---|
| access | `id`, `role`, `sessionId` | `AUTH_JWT_SECRET` | 15m |
| refresh | `sessionId`, `hash` | `AUTH_REFRESH_SECRET` | 30d |

Session stores `id`, `user`, `hash`, `createdAt`, `updatedAt`, `deletedAt`. Token itself not stored. No expiry, device info or previous hashes.

## `POST /api/v1/auth/refresh`
1. **Guard:** `AuthController.refresh`, `@UseGuards(AuthGuard('jwt-refresh'))`.
2. **Strategy:** `JwtRefreshStrategy` reads Bearer header, verifies HS256 signature and `exp` with refresh secret. `validate()` only checks `sessionId` exists. No DB access. Payload becomes `request.user`.
3. **Service:** `AuthService.refreshToken({ sessionId, hash })` generates new hash.
4. **Check and rotate, one step:** `SessionService.updateByHash({ id, hash: old }, { hash: new })`.
   - Relational (`SessionRelationalRepository`): `UPDATE ... WHERE id AND hash`; `affected = 0` returns null. Then `findOne`.
   - Mongo (`SessionDocumentRepository`): `findOneAndUpdate({ _id, hash }, { hash })`.
   - Null gives `401`. Conditional write is atomic, so of two parallel requests with same token only one wins.
5. **User check:** `UsersService.findById(session.user.id)`; missing user or role gives `401`. Role re-read from DB. User `status` not checked.
6. **New tokens:** `getTokensData` with same `sessionId`, new `hash`. Returns `token`, `refreshToken`, `tokenExpires`.

Each refresh changes only `hash` (and normally `updatedAt`). Session id stays. New refresh JWT gets fresh 30d, so window slides with **no absolute session lifetime**.

## Logout
`POST /auth/logout` uses `AuthGuard('jwt')` (**access** token, not refresh), then `AuthService.logout`, `SessionService.deleteById(sessionId)`.
- Relational: soft delete. TypeORM `update` does not filter `deletedAt`, so old token still rewrites hash on the dead row, but following `findOne` excludes it: `401`.
- Mongo: hard delete.
- Only that session ends. Access token stays valid until `exp`, because `JwtStrategy` never checks DB.

Other revocation: password reset deletes all user sessions (`deleteByUserId`). Password change via `PATCH /auth/me` deletes all but current (`deleteByUserIdWithExclude`).

## Security findings

**Stolen refresh token risk.** If an attacker uses a stolen refresh token first, they receive a new valid token pair. The real user's next refresh returns `401`, but the session is not revoked and nothing is logged or flagged by this code. The attacker can keep refreshing indefinitely, as long as they do so within each 30-day window.

Logging in again does not help the user, because it creates a separate session and leaves the attacker's one alive. It ends through a password reset, a password change, logout using a still-valid access token for that session, or manual deletion of the session.

**Fix direction** (not applied): when the signature is valid and the session exists but the hash does not match, revoke the session and raise an alert. Consider an absolute session lifetime too. Decide how to handle legitimate client retries, which would also trigger revocation.

Smaller points:
- `docs/auth.md` says a stolen token "expires on its own". True only if the thief does not keep refreshing.
- No rate limiting bundled (documented choice).
- Admin-side user changes do not revoke sessions: no `sessionService` calls outside `AuthService`.
- Likely bug, inferred from TypeORM source, not reproduced: relational `DELETE /auth/me` soft-deletes user but keeps sessions. On refresh, eager join drops the deleted user, so `session.user.id` probably throws and returns `500` instead of `401`. No tokens issued either way.

Reuse rejection has an e2e test: `test/user/auth.e2e-spec.ts`, "should fail on the second attempt to refresh token with the same token". No code changed.