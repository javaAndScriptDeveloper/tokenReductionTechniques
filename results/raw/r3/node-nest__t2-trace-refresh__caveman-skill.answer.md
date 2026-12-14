**Short answer:** used refresh token cannot be replayed, gets `401`. But replay is **not detected**: session stays alive. Stolen token not yet used **does work**, and thief can keep it going. From code reading only; nothing run, no code changed.

## `POST /api/v1/auth/refresh`

1. **Guard:** `AuthController.refresh` uses `AuthGuard('jwt-refresh')`.
2. **Strategy:** `JwtRefreshStrategy` reads Bearer token, verifies HS256 signature with `auth.refreshSecret`, checks expiry. `validate()` checks only that `sessionId` exists. No DB access. Payload `{sessionId, hash}` becomes `request.user`.
3. **Service:** `AuthService.refreshToken()` makes new `hash` (SHA-256 of `randomStringGenerator()`).
4. **Lookup + rotation in one step:** `SessionService.updateByHash({id, hash: old}, {hash: new})`.
   - TypeORM (`SessionRelationalRepository`): `UPDATE ... WHERE id AND hash`; `affected == 0` returns `null`, else re-reads row.
   - Mongoose (`SessionDocumentRepository`): `findOneAndUpdate({_id, hash}, {hash})`.
   - `null` means `401`. Conditional write, so two parallel refreshes with same token cannot both win.
5. **User check:** `usersService.findById`; no user or role means `401`. Role re-read from DB. User `status` **not** checked.
6. **New tokens:** `getTokensData()` signs access `{id, role, sessionId}` with `auth.secret`, and refresh `{sessionId, hash}` with `auth.refreshSecret`. Returns `token`, `refreshToken`, `tokenExpires`. Example env: 15m access, 30d refresh.

**Stored per session:** `id`, `user`, `hash`, `createdAt`, `updatedAt`, `deletedAt`. No token stored. `hash` is random nonce, kept as is, not a hash of the token. Refresh changes `hash` (and `updatedAt` on TypeORM; Mongoose timestamps should too). Session `id` stays. Login (`validateLogin`, `validateSocialLogin`) creates session.

## Logout and revocation

`POST /auth/logout` uses `AuthGuard('jwt')` (**access** token), then `AuthService.logout` → `deleteById`. TypeORM soft-deletes; Mongoose hard-deletes.

Other revocation:
- `DELETE /auth/sessions/:id`: one own session.
- `resetPassword`: all sessions.
- Password change in `update`: all except current.

Access tokens already issued stay valid until expiry, because `JwtStrategy` never reads DB.

**TypeORM quirk:** `Repository.update` does not filter `deletedAt` (TypeORM 0.3.28 adds that filter to `select` only). Refresh after logout still matches and rotates hash on the deleted row. Following `findOne` hides deleted row, so result is `401` and no tokens. Safe today only because of that second read. Fix: add `deletedAt: IsNull()` to update criteria.

## Stolen token

| Case | Result |
|---|---|
| Victim already refreshed, thief replays old token | `401`; victim unaffected, no alert |
| Thief uses it first | Thief gets new pair; victim gets `401` |
| After logout or revoke | `401` |

Thief-first case is the real risk:
- No reuse detection: mismatch does not delete session.
- Each refresh issues new 30d expiry, and there is no absolute session lifetime. Thief can persist indefinitely.
- Victim logs in again and gets a *new* session; thief's stays until victim revokes it via `/auth/sessions` or resets password.

No binding to device or IP either.

## Other gaps

- Deactivating user or changing password through admin `UsersService.update` does not revoke sessions; refresh keeps working.
- User deletion (`softDelete`) does not delete sessions. Refresh should fail; on TypeORM possibly `500` rather than `401`, since `session.user` may be missing (untested).
- Config does not require the two secrets to differ. If equal, access token passes `jwt-refresh`; on TypeORM `hash: undefined` is silently dropped from `WHERE`, so it would mint a refresh token. Keep secrets distinct.

**Suggested hardening, in order:** revoke session on hash mismatch for a valid-signature token (reuse detection), add absolute session lifetime, reject refresh payload without `hash`.