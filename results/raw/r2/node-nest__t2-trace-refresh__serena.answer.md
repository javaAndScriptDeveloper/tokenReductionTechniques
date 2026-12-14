## Answer: can a used refresh token be replayed?

**No.** Once a refresh token has been used, presenting it again returns 401. There is **no reuse detection**, though: the replay is rejected, but the session is not revoked.

So if an attacker uses a stolen token *before* the real user does, the attacker keeps the session and the real user gets the 401.

## `POST /api/v1/auth/refresh`, end to end

**1. Guard and strategy**
- `AuthController.refresh` is protected by `AuthGuard('jwt-refresh')`, which runs `JwtRefreshStrategy`.
- The token is read from `Authorization: Bearer`. It is verified with `auth.refreshSecret`, restricted to HS256, and its `exp` is checked.
- `validate()` only requires `payload.sessionId`. It does no database lookup.
- The payload is `{ sessionId, hash, iat, exp }`.
- The controller passes `sessionId` and `hash` to `AuthService.refreshToken`.

**2. Session check and rotation, in one step**
- The service generates a new value, `sha256(randomStringGenerator())`.
- It calls `SessionService.updateByHash({ id, hash: oldHash }, { hash: newHash })`.
  - PostgreSQL: `SessionRelationalRepository` runs a conditional `UPDATE ... WHERE id AND hash`, then re-reads the row with `findOne`.
  - MongoDB: `SessionDocumentRepository` uses `findOneAndUpdate({ _id, hash })`.
- No match means `UnauthorizedException`.
- The compare-and-swap is atomic, so of two concurrent requests with the same token only one succeeds.

**3. What is stored and what changes**
- A session holds `id`, `user`, `hash`, `createdAt`, `updatedAt` and `deletedAt`.
- The token itself is not stored. `hash` is not a digest of the token; it is a random per-session nonce, stored as is and embedded in the JWT.
- A refresh changes `hash` and `updatedAt`. The session `id` stays the same.

**4. New tokens**
- `usersService.findById` reloads the user, and a missing user or role gives 401. User `status` is not checked.
- `getTokensData` signs two JWTs:
  - Access token: `{ id, role, sessionId }`, using `auth.secret` (15m in the example env files).
  - Refresh token: `{ sessionId, hash: newHash }`, using `auth.refreshSecret` (30d in the example env files).
- The response is `{ token, refreshToken, tokenExpires }`.

Sessions are first created with the same kind of `hash` in `validateLogin` and `validateSocialLogin`.

## Logout

`POST /auth/logout` uses `AuthGuard('jwt')`, so it takes the **access** token. It calls `AuthService.logout` and then `SessionService.deleteById`.

- **PostgreSQL:** soft delete. TypeORM's `update()` does not filter out soft-deleted rows, so a refresh with the current token still rotates the hash. The following `findOne` does filter them, so the result is 401 and no tokens are issued.
- **MongoDB:** hard delete (`deleteOne`), so nothing matches.

Logout ends refresh for that session only. `JwtStrategy` never checks the database, so **an issued access token keeps working until it expires**.

Other revocation paths:

| Action | Sessions removed |
|---|---|
| `DELETE /auth/sessions/:id` | The chosen one, if it belongs to the caller |
| Password change (`PATCH /auth/me`) | All except the current one |
| Password reset | All |

## Security findings

1. **No reuse detection (the main gap).** A stale `hash` for a live session is a strong sign of theft, but it only produces a 401. Revoking the session at that point would cut off the attacker. A legitimate retry after a lost response looks the same, so you may want a short grace window.
2. **No absolute session lifetime.** Every refresh issues a token with a fresh expiry, so a thief who refreshes often enough keeps access until the session is revoked.
3. **A stolen, unused token works.** It is a plain bearer token with no client or device binding.
4. **Account deletion leaves sessions in place** (`DELETE /auth/me`).
   - PostgreSQL: the user is soft-deleted, so the eager-loaded `session.user` should come back empty. `session.user.id` would then throw, giving a **500 instead of 401**. No tokens are issued.
   - MongoDB: `findById` finds no user, so the result is 401.

I changed no code and ran no requests or tests. This comes from reading the source, plus TypeORM 0.3.28's query builder for the soft-delete behaviour. The 500 in finding 4 is the one I would confirm with a test before reporting it.