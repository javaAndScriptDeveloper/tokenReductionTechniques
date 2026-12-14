## How refresh tokens work

**A stolen refresh token that has already been used can't be replayed.** Each refresh changes the session's stored hash, so the old token stops matching. Two caveats are below.

### `POST /api/v1/auth/refresh`

1. **Guard and strategy.** `AuthController.refresh` (`auth/auth.controller.ts:113`) uses `@UseGuards(AuthGuard('jwt-refresh'))`.
   - `JwtRefreshStrategy` (`auth/strategies/jwt-refresh.strategy.ts`) reads the Bearer token from the Authorization header.
   - It verifies the signature with `auth.refreshSecret`, which is separate from the access-token secret, and pins `algorithms: ['HS256']`.
   - Passport's default `ignoreExpiration: false` makes it reject expired tokens.
   - `validate()` only checks that `payload.sessionId` is present. It does not touch the database.
   - The refresh payload is `{ sessionId, hash, iat, exp }` (`JwtRefreshPayloadType`).
2. **Session lookup and check.** The controller calls `AuthService.refreshToken({ sessionId, hash })` (`auth/auth.service.ts:523`).
   - It generates a new hash: `sha256(randomStringGenerator())`.
   - It calls `SessionService.updateByHash({ id, hash: oldHash }, { hash: newHash })`.
   - That is a single atomic compare-and-swap. The session id and the old hash have to match the stored row, and the row's hash is replaced in the same operation.
   - The relational version (`SessionRelationalRepository.updateByHash`) runs `update({id, hash}, {hash})`, and the document version runs `findOneAndUpdate`.
   - A `null` result throws `UnauthorizedException`.
3. **User check.** `usersService.findById(session.user.id)` must return a user with a role. Otherwise the request gets a 401.
4. **New tokens.** `getTokensData` (`auth.service.ts:599`) signs two tokens.
   - The access token carries `{id, role, sessionId}`, uses `auth.secret`, and expires after `auth.expires`.
   - The refresh token carries `{sessionId, hash: newHash}`, uses `auth.refreshSecret`, and expires after `auth.refreshExpires`.
   - The response is `{token, refreshToken, tokenExpires}`.

### What's stored and what changes

The session row holds `id`, the `user` relation, `hash`, and timestamps including `deletedAt`. Login creates it (`auth.service.ts:74`) with a random SHA-256 `hash`.

- **Stored:** only the session's `hash`, in plaintext. The refresh JWT itself is never stored.
- **Per refresh:** the `hash` is replaced, and the session id stays the same. Each refresh token is therefore bound to one hash value and works once.
- **Expiry:** the refresh token's `exp` is fresh on every refresh, so the session slides. There is no absolute session lifetime.

### Logout

`POST /auth/logout` uses `AuthGuard('jwt')`, which is the access token. It calls `AuthService.logout`, which calls `SessionService.deleteById(sessionId)`.

- **Relational:** this is a `softDelete`, which sets `deletedAt`.
- **Document:** this is a hard `deleteOne`.
- **Other revocation:** password reset and password change call `deleteByUserId` and `deleteByUserIdWithExclude` (`auth.service.ts:415` and `:473`).

A refresh after logout returns 401:

- **Relational:** TypeORM's `update()` doesn't filter out soft-deleted rows, so the stale row's hash may still get rewritten. The follow-up `findOne` does exclude soft-deleted rows. It returns null, so the request ends in `UnauthorizedException`.
- **Document:** the row no longer exists, so `findOneAndUpdate` returns null.

### Replay of a used token

Replaying a token whose hash has already been rotated gets a 401, because the id and old hash no longer match. Concurrent use of the same token is also safe. The compare-and-swap is atomic, so only one request wins.

**Caveats:**
- **No reuse detection.** A replay of an old token just fails. The session isn't revoked, and the family isn't invalidated. If the attacker refreshes before the victim, the attacker holds the valid token and the victim's next refresh fails. Nothing detects or alerts on that, and both parties share one session id. Anyone who holds the newest token can keep refreshing indefinitely, because expiry slides.
- **Access tokens aren't checked against the session.** `JwtStrategy.validate` only checks `payload.id`. After logout or rotation, an already-issued access token stays valid until its own `exp`.

I changed no code.