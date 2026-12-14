## Answer: can a stolen, used refresh token be replayed?

**No, but reuse isn't detected.** Once a token has been used, sending it again returns 401. The session is not revoked, though, so **if an attacker uses a stolen token before the real user does, the attacker keeps the session** and the user gets the 401.

This comes from reading the code and the installed TypeORM source; I didn't run the API or any tests, and changed no files.

## `POST /api/v1/auth/refresh`, end to end

**1. Guard and strategy**
- `AuthController.refresh` is protected by `AuthGuard('jwt-refresh')`, which runs `JwtRefreshStrategy`.
- The strategy takes the token from `Authorization: Bearer`, verifies it as HS256 with `auth.refreshSecret`, and rejects expired tokens.
- `validate()` checks only that `payload.sessionId` exists. It makes no database lookup.
- The token payload is `{ sessionId, hash, iat, exp }`. Access tokens use a different secret, so they are rejected here.

**2. Session check and rotation (one step)**
- `AuthService.refreshToken()` generates a new `hash`: SHA-256 of a random UUID.
- It then calls `SessionService.updateByHash({ id, hash: oldHash }, { hash: newHash })`:
  - **PostgreSQL** (`SessionRelationalRepository`): `UPDATE … WHERE id AND hash`, then `findOne`. No affected row means `null`.
  - **MongoDB** (`SessionDocumentRepository`): `findOneAndUpdate({ _id, hash })`.
- `null` results in 401. The compare-and-swap is atomic, so two concurrent requests with the same token can't both succeed.

**3. User check**
`UsersService.findById(session.user.id)` reloads the user, and a missing user or role gives 401. The role in the new access token is therefore current. User `status` is not checked.

**4. New tokens** (`AuthService.getTokensData`)

| Token | Payload | Secret | Lifetime in the example env files |
|---|---|---|---|
| Access | `id`, `role`, `sessionId` | `auth.secret` | 15m |
| Refresh | `sessionId`, `hash` | `auth.refreshSecret` | 30d |

The response is `{ token, refreshToken, tokenExpires }`.

## What is stored
A session holds `id`, `user`, `hash`, `createdAt`, `updatedAt` and `deletedAt`. Each refresh changes `hash` (and `updatedAt`); the session `id` stays the same. The refresh token itself isn't stored. `hash` is a random per-rotation value, stored as is.

Login (`validateLogin`, `validateSocialLogin`) creates the session and its first `hash`.

## Logout and revocation
- `POST /auth/logout` uses `AuthGuard('jwt')`, so it takes the **access** token. It calls `AuthService.logout` and then `SessionService.deleteById`.
- PostgreSQL soft-deletes the row. The `UPDATE` can still match it, but the following `findOne` skips deleted rows, so refresh returns 401. MongoDB removes the document.
- **Access tokens stay valid after logout** until they expire, because `JwtStrategy` never checks the session.
- A password change revokes the user's other sessions (`deleteByUserIdWithExclude`). A password reset revokes all of them (`deleteByUserId`).

## Security findings

1. **No reuse detection.** A failed hash match only returns 401. After a theft, the real user can end the session with a still-valid access token, or by changing or resetting the password. Logging in again only creates a second session. A fix is to revoke the session when a validly signed token carries an old `hash`.
2. **No absolute session lifetime.** Each refresh issues a new expiry (30d in the examples), so a stolen chain can be kept alive indefinitely.
3. **Hash check can be skipped on PostgreSQL if the refresh secret leaks.** A forged token with `sessionId` and no `hash` passes `validate()`. TypeORM 0.3.28 ignores `undefined` in `where` by default, so the update matches on `id` alone. IDs are sequential, so any session could be taken over. Requiring `payload.hash` in `validate()` closes this.
4. **Soft-deleted users probably get a 500 on PostgreSQL.** Deleting an account doesn't delete its sessions. The user join excludes the deleted user, so `session.user.id` should throw before the 401 check. The hash has already been rotated by then, and no tokens are issued.

I also saw no rate limiting on this endpoint in `src` or `package.json`; a proxy or gateway could still provide it.