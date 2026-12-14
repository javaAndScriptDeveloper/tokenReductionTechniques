Users can now list their sessions and revoke them, on both Postgres and MongoDB. It's committed as `e86ceaa` on a new branch, `feature/auth-sessions`, and not pushed.

**What's in it**
- `GET /api/v1/auth/sessions` returns `id`, `createdAt`, `updatedAt` and `isCurrent`. It never returns the hash or user data.
- `DELETE /api/v1/auth/sessions/:id` returns 204. Unknown, malformed or another user's IDs return 404. Users can also revoke their current session.
- `findByUserId` is in both repositories and in `SessionService`.

**Verification**
- The type check, lint, build and `npm test` (7 of 7) pass.
- I ran both endpoints over HTTP against temporary Postgres and MongoDB containers. A revoked session could no longer refresh its token, while the other sessions were unaffected.

**Tell Security before this ships**
- **Revoking isn't immediate.** The revoked device's access token keeps working until it expires (15 minutes in the example env files), and it could still call the sessions endpoints in that time. Logout already behaves this way. If they need instant cut-off, the JWT check would have to look up the session on every request.
- **The list may include dead sessions.** Nothing I saw removes a session when its refresh token expires, so old devices could stay listed.
- **It doesn't identify devices.** Sessions store no user agent or IP address, so a "devices" screen can only show dates. Adding that would be a separate change.

**Also worth knowing**
- On Postgres, my local run returned timestamps two hours behind the real time (my machine is UTC+2, the database UTC). This comes from the existing column type, and shouldn't happen if the app server runs in UTC.
- The commit credits `Claude Opus 5` because your global instructions say to, though this session ran on Sonnet 5.5.
- Serena reports that this project hasn't been onboarded. I can run that if you like.