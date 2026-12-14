**A stolen refresh token that has already been used cannot be replayed: it gets a 401.** The catch is that reuse isn't treated as a sign of theft. If an attacker uses a stolen token *before* the real user does, the attacker keeps the session and the user is the one rejected.

This comes from reading the code and the TypeORM 0.3.28 source. I didn't run anything or change any code.

## `POST /api/v1/auth/refresh`

**1. Guard and strategy.** `AuthController.refresh` uses `AuthGuard('jwt-refresh')`, which runs `JwtRefreshStrategy`:
- It reads the token from `Authorization: Bearer`.
- It verifies the signature with `auth.refreshSecret` (HS256 only) and checks expiry.
- `validate()` only requires `payload.sessionId`. It does no database lookup.

The token payload is `{ sessionId, hash, iat, exp }`. The controller passes `sessionId` and `hash` to `AuthService.refreshToken()`.

**2. Session check and rotation in one step.** The service generates a new hash (SHA-256 of a random UUID) and calls `SessionService.updateByHash({ id, hash: oldHash }, { hash: newHash })`:
- **Relational:** `SessionRelationalRepository` runs `UPDATE … WHERE id = ? AND hash = ?`. No affected rows means `null`; otherwise it re-reads the session.
- **Document:** `SessionDocumentRepository` uses `findOneAndUpdate({ _id, hash }, { hash })`.

`null` gives a 401. The compare-and-swap is atomic, so two concurrent requests with the same token can't both succeed.

**3. User check.** `UsersService.findById(session.user.id)` must return a user with a role, or the request gets a 401. User `status` is not checked. The hash has already been rotated by this point.

**4. New tokens.** `AuthService.getTokensData()` signs both with `JwtService.signAsync`:

| Token | Payload | Secret | Lifetime (env example) |
|---|---|---|---|
| Access | `id`, `role`, `sessionId` | `auth.secret` | 15m |
| Refresh | `sessionId`, new `hash` | `auth.refreshSecret` | 30d |

The response is `{ token, refreshToken, tokenExpires }`.

## What is stored
A session holds `id`, `user`, `hash`, `createdAt`, `updatedAt` and `deletedAt`. The refresh token itself is not stored, and the hash is a random session version rather than a hash of the token.

Login (`validateLogin`, `validateSocialLogin`) creates the session. Each refresh changes only `hash` and `updatedAt`; the session `id` stays the same.

## Logout and revocation
`POST /auth/logout` uses `AuthGuard('jwt')`, so it takes the **access** token. `AuthService.logout()` calls `SessionService.deleteById()`, which soft-deletes in relational mode and hard-deletes in document mode. Access tokens already issued keep working until they expire, because `JwtStrategy` never checks the session.

In relational mode, `updateByHash` doesn't filter out soft-deleted rows, since TypeORM adds that filter only to selects. A refresh after logout therefore still rewrites the dead row's hash. The following `findOne` does filter it, so the result is still a 401 and no tokens are issued.

| Other action | Effect on sessions |
|---|---|
| `DELETE /auth/sessions/:id` | Deletes that one session, if it belongs to the caller |
| Password reset | Deletes all of the user's sessions |
| Password change via `PATCH /auth/me` | Deletes all except the current one |
| Account deletion | Sessions remain, but refresh should fail at the user check |

## Security gaps
1. **No reuse detection.** A stale hash returns 401 but leaves the session alive. A thief who refreshed first keeps access.
2. **A password change may not evict that thief.** They share the victim's `sessionId`. If the victim still has a valid access token for it, `PATCH /auth/me` preserves exactly that session. Password reset, logout or revoking the session does end it.
3. **No absolute session lifetime.** Every refresh issues a new refresh token with a fresh expiry, so an active thief can continue indefinitely.
4. **Other account changes don't revoke sessions.** Only `AuthService` deletes them, so deactivating a user or changing their password through the users module leaves sessions working.
5. **Secret separation is not enforced.** `JwtRefreshStrategy` doesn't require `payload.hash`. If both secrets were set to the same value, an access token would pass the guard. I haven't verified whether the database update would then reject it. Requiring `hash` and distinct secrets would close this.

The usual fix for gaps 1 and 2 is to revoke the session when a validly signed token carries a stale hash. That needs care so legitimate client retries or parallel refreshes don't log users out.