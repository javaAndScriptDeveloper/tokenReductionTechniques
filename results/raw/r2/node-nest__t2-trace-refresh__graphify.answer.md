**A refresh token that has already been used cannot be replayed: it gets a 401.** A stolen token that has not been used yet does work, and whoever uses it first takes over the session. The reuse is not detected and the session is not revoked. I got this from reading the code (and the installed TypeORM 0.3.28 source); I did not run requests or tests, and I changed nothing.

## `POST /api/v1/auth/refresh`

**1. Guard and strategy.** `AuthController.refresh` uses `@UseGuards(AuthGuard('jwt-refresh'))`, which runs `JwtRefreshStrategy` (`src/auth/strategies/jwt-refresh.strategy.ts`):
- It reads the token from `Authorization: Bearer`.
- It verifies the HS256 signature with `auth.refreshSecret`, and passport-jwt checks expiry.
- `validate()` only requires `payload.sessionId`, and does not touch the database.

The payload is `{ sessionId, hash }`. Access tokens are signed with a different secret (`auth.secret`), so they fail here as long as the two secrets differ.

**2. Session check and rotation.** The controller passes `sessionId` and `hash` to `AuthService.refreshToken` (`src/auth/auth.service.ts:524`). It generates a new hash (SHA-256 of a random string) and calls `SessionService.updateByHash({ id, hash: oldHash }, { hash: newHash })`. Lookup and rotation are one conditional write:
- **Relational:** `SessionRelationalRepository.updateByHash` runs `UPDATE ... WHERE id = ? AND hash = ?`. If no row is affected it returns null; otherwise it re-reads the row.
- **Document:** `SessionDocumentRepository.updateByHash` uses `findOneAndUpdate({ _id, hash })`.

A null result means `UnauthorizedException`. Because the write is atomic, only one of two concurrent requests with the same token can succeed.

**3. User check.** `UsersService.findById(session.user.id)` must return a user with a role, or the request gets a 401. The role in the new access token is therefore current. User status (inactive) is not checked.

**4. New tokens.** `AuthService.getTokensData` signs:
- an access token `{ id, role, sessionId }` with `auth.secret` (15m in the example env)
- a refresh token `{ sessionId, hash: newHash }` with `auth.refreshSecret` (30d)

It returns `{ token, refreshToken, tokenExpires }`.

## What is stored

A session holds `id`, `user`, `hash`, `createdAt`, `updatedAt` and `deletedAt`. The token itself is not stored, and `hash` is a random nonce kept in plain form, not a hash of the token. Each refresh changes only `hash` and `updatedAt`; the session `id` stays the same. Login (`validateLogin`, `validateSocialLogin`) creates the session.

## Logout and other revocation

`POST /auth/logout` uses `AuthGuard('jwt')`, so it takes the **access** token. It calls `AuthService.logout`, then `SessionService.deleteById`.
- **Relational:** this is a soft delete. TypeORM's `update()` does not filter out soft-deleted rows, so an old refresh token still matches the `UPDATE` and rotates the dead row's hash. The re-read then excludes the row, so the response is still 401. This is safe, but only because of that second query.
- **Document:** the session is hard-deleted.

`DELETE /auth/sessions/:id` removes one of your own sessions. A password reset removes all of them, and changing your password through `PATCH /auth/me` removes all except the current one.

## Replay and theft

| Scenario | Result |
|---|---|
| Attacker replays a token the user already rotated | 401; the user's session is unaffected |
| Attacker uses a stolen token **before** the user does | Attacker gets a new token pair; the user gets 401 on their next refresh |
| Attacker keeps refreshing after that | Works indefinitely while they refresh within each token's lifetime |

## Security gaps

1. **No reuse detection.** A stale hash just returns 401, and the attacker's chain survives. The usual fix is to revoke the session when a validly signed token carries a stale hash for it. That also logs out legitimate clients that retry or refresh in parallel, unless you allow a short grace period.
2. **No absolute session lifetime.** Each refresh issues a new token with a full expiry, and nothing checks `createdAt`.
3. **Access tokens outlive logout.** `JwtStrategy` never looks up the session, so an access token stays valid until it expires (up to 15m with the example setting).
4. **Admin changes may not revoke sessions.** `UsersService` has no session handling, so changing a user's password or status there leaves refresh tokens working.

A user who is suddenly logged out after theft can sign in again, but that creates a new session and leaves the attacker's alive. They need to revoke it from the sessions list, or reset or change their password.