**A used refresh token can't be replayed: it gets a `401`. But the replay isn't treated as theft.** The session stays alive, so whoever refreshed first keeps a working token chain. I traced this by reading the code and the installed TypeORM source; I didn't run the app or tests, and I changed nothing.

## Issuing
`AuthService.validateLogin` and `validateSocialLogin` generate `hash` (SHA-256 of a random string) and store it in a new session row with the user. `getTokensData` then signs two JWTs:

| Token | Payload | Secret | Lifetime in the env examples |
|---|---|---|---|
| Access | `id`, `role`, `sessionId` | `auth.secret` | 15m |
| Refresh | `sessionId`, `hash` | `auth.refreshSecret` | 30d |

The refresh token itself isn't stored. The session holds only `user`, `hash` and timestamps.

## `POST /api/v1/auth/refresh`
1. **Guard:** `AuthController.refresh` uses `AuthGuard('jwt-refresh')`.
2. **Strategy:** `JwtRefreshStrategy` reads the Bearer token and verifies the HS256 signature with `auth.refreshSecret`, plus expiry. `validate()` only checks that `sessionId` is present; it does no database lookup.
3. **Rotation:** `AuthService.refreshToken` generates a new hash and calls `SessionService.updateByHash({ id: sessionId, hash: oldHash }, { hash: newHash })`. Lookup, check and swap happen in one conditional write:
   - **PostgreSQL:** `SessionRelationalRepository.updateByHash` runs `UPDATE … WHERE id AND hash`. If no row is affected it returns `null`; otherwise it re-reads the row.
   - **MongoDB:** `SessionDocumentRepository.updateByHash` uses `findOneAndUpdate({ _id, hash })`.
4. **Rejection:** no matching session means `UnauthorizedException`. So does a user that `UsersService.findById` can't find or that has no role.
5. **New tokens:** `getTokensData` signs a new pair with the same `sessionId`, the new hash and the role re-read from the database. The response is `token`, `refreshToken` and `tokenExpires`.

On each refresh the stored `hash` and `updatedAt` change; the session ID and user don't. Of two concurrent requests with the same token, only one succeeds.

## Logout and revocation
`POST /logout` uses `AuthGuard('jwt')`, so it takes the **access** token. `AuthService.logout` calls `SessionService.deleteById`:
- **PostgreSQL:** a soft delete (sets `deletedAt`). TypeORM's `UPDATE` doesn't filter out soft-deleted rows, so an old token still rotates the hash on the dead row. The re-read then finds nothing and returns `401`, so no tokens are issued.
- **MongoDB:** a hard delete (`deleteOne`).

Sessions are also removed by `DELETE /sessions/:id` (that one), a password reset (all) and a password change through `PATCH /auth/me` (all but the current one).

## Stolen tokens
| Scenario | Result |
|---|---|
| Attacker uses a token the user has already refreshed | `401` |
| Attacker refreshes **before** the user does | Attacker gets a valid new pair; the user gets `401` on their next refresh |
| Token used after logout or revocation | `401` |

## Gaps, most important first
1. **No reuse detection.** A stale hash matches nothing, and nothing else happens: no session revocation and, in this code path, no log entry. A user who hits `401` and logs in again creates a second session, while the attacker's stays active.
2. **No absolute session lifetime.** Each refresh issues a new full-length refresh token, so a stolen chain can be kept alive indefinitely until the session is revoked.
3. **Access tokens outlive logout.** `JwtStrategy` is stateless, so they work until they expire, including on the session-management and `PATCH /me` endpoints.
4. **User status isn't checked on refresh.** Setting a user to inactive doesn't stop their refreshes. Session deletion is only called from `AuthService`, so an admin changing a user's password or status doesn't revoke sessions either.

For the first gap, the usual fix is to revoke the whole session when a validly signed token has a known `sessionId` but a stale hash. That needs care with clients that send parallel refreshes, which would otherwise be logged out.