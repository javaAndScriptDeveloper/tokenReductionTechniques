## How refresh tokens work in `POST /api/v1/auth/refresh`

**Verdict: a stolen refresh token that has already been used cannot be replayed.** It fails with 401. The scheme has no reuse detection, though, so the thief can still win the race (see Gaps).

### 1. Route and token validation
- `AuthController.refresh()` in `auth/auth.controller.ts:113` is guarded by `@UseGuards(AuthGuard('jwt-refresh'))`.
- That guard runs `JwtRefreshStrategy` (`auth/strategies/jwt-refresh.strategy.ts`).
  - It reads the bearer token from the `Authorization` header.
  - It verifies an HS256 signature against `auth.refreshSecret`, which is separate from the access-token secret `auth.secret`.
  - `passport-jwt` rejects expired tokens by default. Expiry comes from `AUTH_REFRESH_TOKEN_EXPIRES_IN`, which is 30d in both env-example files.
- `validate()` only checks that `payload.sessionId` exists. It does no database lookup.
- The refresh payload is `{ sessionId, hash }`. It has no user id.

### 2. Session lookup and check
- The controller calls `AuthService.refreshToken({ sessionId, hash })` (`auth/auth.service.ts:523`).
- That calls `SessionService.updateByHash({ id, hash: oldHash }, { hash: newHash })`. The new hash is `sha256(randomStringGenerator())`.
- The lookup, check and rotation are one conditional write on `id = sessionId AND hash = <hash from the token>`:
  - **Relational:** `repository.update({id, hash}, {hash})`. It returns null if `affected` is 0, then re-reads the row with `findOne`.
  - **Document:** `findOneAndUpdate({_id, hash}, {hash}, {new: true})`.
- If no row matches, the service throws `UnauthorizedException`.
- If a row matches, the service loads the user with `usersService.findById`. It throws `UnauthorizedException` if the user or their role is missing.

### 3. What is stored and what changes on each refresh
- The `Session` row holds `id`, `user`, `hash` and timestamps. The `hash` is a random server-side value, and it is the only secret state.
- Login and social login create the session with `sessionService.create({user, hash})` (`auth.service.ts:79` and `:176`).
- Each refresh overwrites `hash` with a fresh random value. The session id and user stay the same.
- There is no stored token, no token family and no used-token list. The refresh JWT is stateless except for the `hash` claim, which is compared with the stored hash.

### 4. Producing the new tokens
- `getTokensData()` (`auth.service.ts:599`) signs two JWTs.
  - **Access token:** `{id, role, sessionId}`, signed with `auth.secret`, lifetime `auth.expires`.
  - **Refresh token:** `{sessionId, hash: newHash}`, signed with `auth.refreshSecret`, lifetime `auth.refreshExpires`.
- It returns `{token, refreshToken, tokenExpires}`.
- Each refresh issues a new 30-day refresh token, so the lifetime slides. There is no absolute session cap.

### 5. Logout
- `POST /auth/logout` uses `AuthGuard('jwt')`, which means the access token. The refresh token is not involved.
- It calls `AuthService.logout({sessionId})`, then `SessionService.deleteById`.
  - **Relational:** this is a TypeORM `softDelete`.
  - **Document:** this is a `deleteOne`.
- After logout the session is gone:
  - **Document:** `findOneAndUpdate` matches nothing, so refresh returns 401.
  - **Relational:** the soft-deleted row may still be updated, because TypeORM's `update()` doesn't filter on `deletedAt`. The `findOne` that follows does filter it. So it returns null and refresh still gives 401, but the hash on the deleted row is rewritten. That is harmless.

### Replay of a used token
The old token carries the previous `hash`. The stored hash has already changed, so the conditional update matches nothing and the API returns 401. The compare-and-set is atomic in a single statement, so two concurrent uses of the same token cannot both succeed.

### Gaps worth knowing
- **No reuse detection.** A replayed old token gets a 401, but the session isn't revoked. If the attacker refreshes first, the victim's next refresh fails, and the attacker keeps a valid chain until logout or password change. Nothing flags the theft or kills the session.
- **Access tokens outlive logout.** `JwtStrategy` never checks the session or the user, as its comment says. A stolen access token works until `auth.expires` even after logout.
- **No binding to a device or IP, and no absolute lifetime.** A sliding 30d window can stay alive indefinitely.
- **Other session revocation:** `deleteByUserId` and `deleteByUserIdWithExclude` exist. I did not trace which flows, such as password change, call them.

I changed no code.