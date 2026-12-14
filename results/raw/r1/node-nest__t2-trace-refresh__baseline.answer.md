## How refresh tokens work

**Short answer:** a used refresh token can't be replayed. But reuse isn't detected, so if a thief uses a stolen token *first*, they keep the session and the real user just gets a 401.

I traced this by reading the code. I didn't run the app or any tests, and I changed nothing.

### What the client holds and what the server stores

Login (`AuthService.validateLogin` or `validateSocialLogin`) generates `hash = sha256(randomStringGenerator())` and creates a `Session` row (`id`, `user`, `hash`, timestamps). `getTokensData` then signs two JWTs:

| Token | Payload | Secret | Lifetime in `env-example` |
|---|---|---|---|
| access | `{id, role, sessionId}` | `auth.secret` | 15m |
| refresh | `{sessionId, hash}` | `auth.refreshSecret` | 30d |

The server doesn't store the refresh token itself, only the session's current `hash`, in plaintext.

### `POST /api/v1/auth/refresh`

1. **Guard:** `AuthGuard('jwt-refresh')` runs `JwtRefreshStrategy`. It reads the Bearer token and verifies the HS256 signature with the refresh secret, plus `exp`. `validate()` only checks that `sessionId` is present. There is no database access here.
2. **Controller:** `AuthController.refresh` passes `sessionId` and `hash` to `AuthService.refreshToken`.
3. **Check and rotate in one step:** a new random hash is generated, then `SessionService.updateByHash({id, hash: oldHash}, {hash: newHash})` runs.
   - Postgres: `SessionRelationalRepository` issues a conditional `UPDATE`. Zero affected rows returns `null`; otherwise it re-reads the row.
   - Mongo: `SessionDocumentRepository` uses `findOneAndUpdate({_id, hash})`.
   - `null` results in a 401. Of two concurrent requests with the same token, only one can succeed.
4. **User check:** `usersService.findById(session.user.id)`; a missing user or role gives a 401. The role is re-read, so role changes apply from this point. User status is not checked.
5. **Issue tokens:** `getTokensData` returns `{token, refreshToken, tokenExpires}` with the same `sessionId` and the new hash.

Each refresh changes only `hash` (and `updatedAt`, via ORM timestamps). The session ID stays the same.

In Postgres, the `UPDATE` doesn't filter out soft-deleted sessions, so a revoked session's hash still gets rotated. The following read excludes it, so the request still returns 401 and no tokens are issued.

### Logout and revocation

- `POST /auth/logout` is guarded by `AuthGuard('jwt')`, so it takes the **access** token. It calls `SessionService.deleteById`: a soft delete in Postgres, a hard delete in Mongo. The session can't be refreshed afterwards.
- `JwtStrategy` never looks up the session, so **an access token stays valid until it expires**, even after logout or revocation.
- Other ways sessions are removed:
  - `DELETE /auth/sessions/:id` removes one of your own sessions.
  - A password change through `PATCH /auth/me` removes all sessions except the current one.
  - A password reset removes all of them.

### Can a stolen, already-used token be replayed?

**No.** Its `hash` no longer matches, so `updateByHash` returns `null` and the request gets a 401. The signature still verifies, but that isn't enough.

### Weaknesses

1. **No reuse detection.** A stale token gets a 401, but the session isn't revoked and nothing in this path logs it. If the attacker refreshes first, their token chain stays live while the victim is logged out. Logging in again creates a new session and leaves the attacker's in place, until the victim revokes it or changes or resets the password.
2. **No absolute session lifetime.** Each refresh issues a new token with a full expiry, so a session that keeps being refreshed never ends.
3. **No rate limiting visible in the app code.** I found no throttling under `src/`; a proxy or gateway could still provide it.
4. **Rotation happens before the remaining steps.** If the user lookup or signing fails after the update, the client's token is already dead.
5. **Admin changes don't revoke sessions.** `UsersService` makes no session calls, so an admin changing a user's password or status leaves their refresh tokens working.
6. **Soft-deleted users in Postgres (inferred, worth testing).** Deleting an account doesn't delete its sessions. On refresh, the user relation would probably load as empty, making `session.user.id` throw a 500 instead of a 401. No tokens would be issued.

The most worthwhile fix is for the first item: when a validly signed token has a stale hash for an existing session, revoke that session and log it. A short grace window may be needed so that legitimate concurrent refreshes don't log users out.