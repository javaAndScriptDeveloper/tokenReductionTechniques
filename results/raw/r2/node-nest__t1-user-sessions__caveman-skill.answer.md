Both endpoints done, committed as `465e232` on new branch `feat/auth-sessions`. Not pushed.

**Security warning, tell the security team:** revoking a session does not cut off access immediately. The revoked device can no longer refresh its token, but its current access token keeps working until it expires (15 minutes in the example env files). I confirmed this on both databases: `/me` returned 200 with a revoked session's token. This follows the existing stateless `JwtStrategy`, so logout behaves the same way. If they need instant cutoff, the strategy must check the session in the DB on every request; I did not change that.

**Built**
- `GET /api/v1/auth/sessions`: `id`, `createdAt`, `updatedAt`, `isCurrent`. No hash, no user.
- `DELETE /api/v1/auth/sessions/:id`: 204. Unknown, foreign or malformed id gives 404.
- `findByUserId` in both repositories and `SessionService`.
- Unit tests for service and controller.

**Verified**
- `tsc --noEmit` clean, `npm test` 8/8.
- Live run on throwaway Postgres and MongoDB containers, both variants: list, own delete 204, repeat/foreign/junk delete 404, no token 401, refresh after revoke 401. Containers removed.
- No e2e test added to `test/`.

**Also know**
- List may include stale sessions: rows are not removed when refresh token expires.
- User can revoke own current session; works like logout.
- `superpowers` skills not installed here; did test-first by hand.
- Commit trailer says `Claude Opus 5`, as your global `CLAUDE.md` requires, though this session ran Sonnet 5.5. Update that line if unwanted.