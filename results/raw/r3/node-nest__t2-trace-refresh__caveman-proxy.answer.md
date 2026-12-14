## Refresh tokens in `POST /api/v1/auth/refresh`

I only read the code. I didn't run the endpoint or change anything.

### 1. Validation (guard and strategy)
- `AuthController.refresh` (`auth/auth.controller.ts:113`) uses `@UseGuards(AuthGuard('jwt-refresh'))`.
- That guard runs `JwtRefreshStrategy` (`auth/strategies/jwt-refresh.strategy.ts`).
  - It reads the token from the `Authorization: Bearer` header.
  - It verifies an HS256 signature against `auth.refreshSecret`, which is a different secret from the access-token secret. It also checks `exp`.
  - `validate()` only checks that `payload.sessionId` is present. There is no database access at this stage.
- The refresh JWT payload is `{ sessionId, hash }`. It has no user id.
- The controller passes `request.user.sessionId` and `request.user.hash` to `AuthService.refreshToken`.

### 2. Session lookup and check (`AuthService.refreshToken`, `auth.service.ts:523`)
- The service generates a new random hash: `sha256(randomStringGenerator())`.
- It then calls `SessionService.updateByHash({id: sessionId, hash: oldHash}, {hash: newHash})`. The lookup and the rotation are one conditional write.
  - **Relational:** `UPDATE session SET hash=new WHERE id=? AND hash=old`. It returns null if `affected` is 0. A soft-deleted row isn't matched, because TypeORM's `update` doesn't filter soft-deleted rows. I didn't verify this.
  - **Document:** `findOneAndUpdate({_id, hash: old}, {hash: new})`.
- If no row matches, it throws `UnauthorizedException`. That happens when the session was logged out, never existed, or the hash is stale.
- It then loads the user with `usersService.findById(session.user.id)` and throws 401 if the user or role is missing.

### 3. Rotation: what is stored and what changes
- The session row (`Session`: `id`, `user`, `hash`, timestamps) stores only the current opaque `hash`. The token itself isn't stored.
- On each refresh, `hash` is replaced. The `sessionId` stays the same, so there is one session per login.
- `getTokensData` (`auth.service.ts:~610`) signs two new tokens.
  - **Access token:** `{id, role, sessionId}` signed with `auth.secret`, expiring after `auth.expires`.
  - **Refresh token:** `{sessionId, hash: newHash}` signed with `auth.refreshSecret`, expiring after `auth.refreshExpires`.
- The refresh expiry is not slid from the old token. It restarts at `auth.refreshExpires` on every refresh, so a session can last indefinitely while it is used.

### 4. Logout
- `POST /auth/logout` is guarded by the access-token strategy (`AuthGuard('jwt')`, `JwtStrategy`). It calls `AuthService.logout`, which calls `sessionService.deleteById(sessionId)`.
  - Relational: a soft delete.
  - Document: `deleteOne`.
- After logout, any refresh token for that session fails the conditional update and returns 401.
- The access token is not revoked. `JwtStrategy.validate` doesn't touch the database (the code comment says so). It stays valid until `exp`, even after logout or session deletion.
- Logout needs a valid access token. An expired one can't log out.

### 5. Replay of a stolen, already-used refresh token
- **Sequential replay is rejected.** After one refresh, the stored hash is the new value. Replaying the old token sends the old hash, the `WHERE hash=old` update matches nothing, and the API returns 401. The signature and `exp` still verify, but the hash check fails.
- **A concurrent race is closed.** The update is atomic and compare-and-set. Two simultaneous requests with the same token can't both succeed.
- **There is no reuse detection.**
  - A replay of an old token just returns 401. It does not revoke the session.
  - If an attacker refreshes first, they hold the valid token, and the legitimate user's next refresh gets a 401. The attacker's session then continues, and nothing flags it.
- **An unused stolen token is fully usable** until it is rotated or expires, or until logout or session deletion.
- **Other bounds on a stolen token:**
  - The hash is only a rotating session-state check. It isn't bound to a device or IP.
  - Password change flows probably call `deleteByUserId` or `deleteByUserIdWithExclude`, but I didn't verify them.