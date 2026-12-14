Both session endpoints are in, for both databases, and committed on a new branch, `feat/auth-sessions` (`HEAD` was detached). Nothing is pushed.

- **`GET /api/v1/auth/sessions`** returns `id`, `createdAt`, `updatedAt` and `isCurrent`, and never the hash.
- **`DELETE /api/v1/auth/sessions/:id`** returns 204. It returns 404 for another user's session, a missing one or a malformed id. Users can revoke their current session, which works like logout.

**Checks:** `npm test` (8 new tests), `tsc`, lint and build pass. I also ran the app against temporary Postgres and Mongo containers, since removed, and listing, revoking and the 404 cases behaved correctly on both.

**Tell Security before shipping**
- **Revocation isn't immediate.** A revoked device can't refresh its token, but its current access token keeps working until it expires (15 minutes in the example env files). I confirmed this on both databases. Logout already behaves this way; cutting access instantly would mean checking the session in the database on every request.
- **The list can include dead sessions.** Nothing removes a session when its refresh token expires, so old devices stay listed until revoked.

**Also worth knowing**
- I added the new response DTO to both `.install-scripts/scripts/remove-*.ts` files, so removing one database still cleans it up properly.
- In my local Postgres run, timestamps appeared to be 2 hours off, probably because the app and database were in different time zones. That comes from the existing column setup, but a devices screen would make it visible if your servers differ that way.
- The `superpowers` skills in your global instructions aren't installed here, so I followed those steps manually. The commit credits Claude Opus 5 as your instructions specify, though this session ran on Sonnet 5.5.