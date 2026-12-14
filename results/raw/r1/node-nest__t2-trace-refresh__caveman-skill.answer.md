**Verdict: a used refresh token cannot be replayed, but theft is not detected.** If the thief uses a stolen token before the victim does, the thief gets a valid token chain and keeps the session.

From code reading only. I changed nothing and ran no tests.

## `POST /api/v1/auth/refresh`

**1. Guard and strategy**
- `AuthController.refresh` uses `@UseGuards(AuthGuard('jwt-refresh'))`, which runs `JwtRefreshStrategy` (`src/auth/strategies/jwt-refresh.strategy.ts`).
- Reads Bearer header. Verifies HS256 signature with `auth.refreshSecret`, plus `exp` (passport-jwt default).
- `validate()` only checks `payload.sessionId` exists. No DB hit. Failure → 401.
- Payload: `{ sessionId, hash, iat, exp }`.

**2. Session check and rotation** (`AuthService.refreshToken`)
- Makes new `hash = sha256(randomStringGenerator())`.
- `SessionService.updateByHash({ id, hash: oldHash }, { hash: newHash })` does check and swap in one conditional write:
  - `SessionRelationalRepository`: `UPDATE ... WHERE id AND hash`; `affected = 0` → `null`. Then `findOne`, which skips soft-deleted rows.
  - `SessionDocumentRepository`: `findOneAndUpdate({ _id, hash })`.
- `null` → 401. Two concurrent requests with same token: only one wins.

**3. User check**
- `UsersService.findById(session.user.id)`; missing user or role → 401.
- Role is re-read, so role change applies at next refresh. **User `status` is not checked.**

**4. New tokens** (`AuthService.getTokensData`, `JwtService.signAsync`)

| Token | Claims | Secret | Lifetime (env example) |
|---|---|---|---|
| access | `id`, `role`, `sessionId` | `auth.secret` | 15m |
| refresh | `sessionId`, `hash` (new) | `auth.refreshSecret` | 30d |

Response: `{ token, refreshToken, tokenExpires }`.

## What is stored
`Session`: `id`, `user`, `hash`, `createdAt`, `updatedAt`, `deletedAt`. Refresh token itself is not stored. `hash` is a random per-rotation nonce (not a hash of the token), stored as is.

Each refresh changes `hash` (and `updatedAt`). Session `id` stays. Login (`validateLogin`, `validateSocialLogin`) creates a new session row.

## Logout
- `POST /auth/logout` → `AuthGuard('jwt')` (**access** token) → `AuthService.logout` → `SessionService.deleteById`.
- Relational: soft delete. Mongo: `deleteOne`. Later refresh → 401.
- **Access tokens stay valid until expiry**: `JwtStrategy` never checks the session.

Other revocation:
- `resetPassword` → `deleteByUserId` (all sessions).
- Password change in `AuthService.update` → `deleteByUserIdWithExclude` (all but current).
- `softDelete` of user leaves session rows; refresh fails because user lookup returns nothing.

## Replay and theft
- **Victim refreshes first:** stolen copy gets 401. The e2e test "should fail on the second attempt to refresh token with the same token" (`test/user/auth.e2e-spec.ts`) covers this kind of replay.
- **Thief refreshes first:** victim gets 401, thief holds the live token. Reuse of the old token does **not** revoke the session.
- Each refresh issues a new 30d token, and there is no absolute session lifetime. Thief can stay in indefinitely by refreshing.
- Victim logging in again creates a separate session; the thief's survives. Victim can log out the stolen session only while still holding an unexpired access token for it. Otherwise a password reset or change is needed.

## Findings and suggested fixes (not applied)
1. **No reuse detection.** On a valid signature with mismatched `hash`, delete that session and log it. This ends the thief's chain when the victim next tries to refresh. Allow for client retries or parallel refreshes, which would trigger it too.
2. **No absolute session expiry.** Cap by `session.createdAt`.
3. **Status not checked on refresh, and I found no session revocation on admin updates** (deactivation or password change through the users service). Those sessions keep refreshing.
4. **No rate limiting** seen in `src`; a proxy or gateway may cover it.