Both session endpoints are in and work against real Postgres and MongoDB. It's committed as `d69c58a` on a new branch, `feat/auth-sessions`, because `HEAD` was detached. It isn't pushed.

**One thing to tell Security:** revoking a session doesn't cut that device off immediately. It can't refresh any more, but its current access token keeps working until it expires (15 minutes in the example env files). I confirmed this in both databases: a revoked token could still list sessions, so it could also revoke your other sessions during that window.

This comes from the existing design, where the access token is never checked against the database. If "revoke" has to take effect instantly, `JwtStrategy` would need a session lookup on every authenticated request. I didn't change that without your go-ahead.

**What's implemented**
- `GET /api/v1/auth/sessions` returns `id`, `createdAt`, `updatedAt` and `isCurrent`, never the hash or user.
- `DELETE /api/v1/auth/sessions/:id` returns 204. Another user's session, an unknown id or a malformed one like `abc` returns 404.
- `findByUserId` is added to the repository (relational and document) and to `SessionService`.
- You can revoke your current session, which works like logging out.

**Verification**
- `npm test` passes (11 new tests), and `tsc --noEmit` and lint are clean. The unit tests stub the database config so they run without a `.env`.
- In a live run on both databases, list, revoke, the 404 cases, 401 without a token and blocked refresh all behaved as described. I didn't run the repo's e2e suite.
- The commit hook's test run passed but warned that a Jest worker didn't exit cleanly. I didn't investigate it.

The superpowers skills your instructions mention aren't installed here, so I wrote the failing tests first and verified by hand.