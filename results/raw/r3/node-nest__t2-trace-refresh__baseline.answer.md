**An already-used refresh token cannot be replayed**, because each refresh changes the session's hash. A stolen token that has **not** been used yet does work, and the API never detects the theft. This comes from reading the code; I didn't run anything and changed nothing.

## The token
`AuthService.validateLogin` and `validateSocialLogin` create a random `hash` (SHA-256 of a random UUID) and store it on a new session row. `getTokensData` then signs two JWTs:

| Token | Claims (plus `iat`, `exp`) | Secret | Lifetime in `env-example` |
|---|---|---|---|
| Access | `id`, `role`, `sessionId` | `AUTH_JWT_SECRET` | 15m |
| Refresh | `sessionId`, `hash` | `AUTH_REFRESH_SECRET` | 30d |

The session stores `id`, `user`, `hash` and timestamps. It doesn't store the token, and it has no expiry, token history or device data.

## `POST /api/v1/auth/refresh`
1. **Guard and strategy.** `AuthController.refresh` uses `AuthGuard('jwt-refresh')`, which runs `JwtRefreshStrategy`. It reads the Bearer token and checks the HS256 signature with the refresh secret, plus `exp`. `validate()` only requires `sessionId`; there is no database access at this stage.
2. **Controller.** It passes `{ sessionId, hash }` from the payload to `AuthService.refreshToken`.
3. **Lookup, check and rotation in one step.** The service makes a new random hash and calls `SessionService.updateByHash({ id, hash: oldHash }, { hash: newHash })`:
   - **PostgreSQL** (`SessionRelationalRepository`): `UPDATE … WHERE id AND hash`. If no row is affected it returns `null`; otherwise it re-reads the session with `findOne`.
   - **MongoDB** (`SessionDocumentRepository`): `findOneAndUpdate({ _id, hash: oldHash }, { hash: newHash })`.
   
   `null` gives a 401. Because it is a conditional write, two concurrent requests with the same token can't both succeed.
4. **User check.** `usersService.findById(session.user.id)` must return a user with a role, or the result is 401. User status is not checked.
5. **New tokens.** `getTokensData` uses the current role, the same `sessionId` and the new hash. It returns `token`, `refreshToken` and `tokenExpires`.

On each refresh only `hash` and `updatedAt` change in the session. The new refresh token gets a fresh `exp`.

## Logout and revocation
`POST /auth/logout` uses `AuthGuard('jwt')`, so it takes the **access** token. It calls `AuthService.logout`, then `SessionService.deleteById`:
- **PostgreSQL:** soft delete (`deletedAt` is set). The `UPDATE` in step 3 doesn't filter on `deletedAt`, so it can still match the row and change its hash. The following `findOne` excludes deleted rows, so the result is still 401.
- **MongoDB:** hard delete.

The same repositories handle other revocations:
- `DELETE /auth/sessions/:id` removes one of your own sessions.
- A password reset removes all of the user's sessions.
- A password change through `PATCH /auth/me` removes all sessions except the current one.

`JwtStrategy` never reads the session, so **access tokens keep working until they expire**, even after logout or revocation.

## Replay and theft

| Scenario | Result |
|---|---|
| Old token used after the real user has refreshed | 401. The session stays alive. |
| Attacker uses a stolen token **first** | Attacker gets new tokens. The real user gets 401 on their next refresh. |
| Attacker keeps refreshing | Access continues indefinitely, as long as each refresh happens before the current token expires. |

## Security gaps, most important first
1. **No reuse detection.** A hash mismatch just returns 401 and doesn't revoke the session or log anything. In the theft case the victim sees a logout, and logging in again creates a *new* session, leaving the attacker's alive. It ends through session revocation, a password reset or change, or expiry if the attacker stops refreshing. Common practice is to revoke the session when an old token is reused.
2. **No absolute session lifetime.** Every refresh restarts the 30 days.
3. **Some account changes don't revoke sessions.** `softDelete` leaves session rows in place, although refresh then fails at the user lookup. From the code I read, email changes and admin edits (including password changes) don't remove sessions either.
4. **Minor hardening.** `JwtRefreshStrategy.validate` doesn't require `hash`. With TypeORM 0.3.28's default handling of `undefined` in `where` clauses, a token without it would probably match on `id` alone. Exploiting this requires the refresh secret, so it isn't reachable otherwise.