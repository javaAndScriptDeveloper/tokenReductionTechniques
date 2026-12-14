This ticket is already implemented on `feature/auth-sessions`, in commit `e86ceaa` ("add endpoints to list and revoke active sessions"), so I changed nothing. I checked that commit against your requirements and they're all covered:

| Requirement | Status |
|---|---|
| `GET /api/v1/auth/sessions`, JWT-protected | Returns `id`, `createdAt`, `updatedAt` and marks the current session with `isCurrent`. Fields are copied one by one, so the hash and user can't leak. |
| `DELETE /api/v1/auth/sessions/:id`, JWT-protected | Returns 204. Unknown, malformed and other users' ids all get 404. |
| `findByUserId` | Present in the abstract repository, the relational and document versions, and `SessionService`. |
| Revoked sessions disappear from the list | The relational version soft-deletes and its queries skip deleted rows. The document version deletes the record. |
| Unit tests | Cover the service and controller logic. |

I ran these just now:
- `npx tsc --noEmit -p tsconfig.json` passed.
- `npm test` passed: 7 tests in 3 suites.
- ESLint on `src/auth` and `src/session` passed.

The unit tests use mocks, and I didn't run the end-to-end tests, so neither endpoint has been tried against a real PostgreSQL or MongoDB.

**Tell Security before the "devices" screen ships:**
- **Revoking isn't immediate.** It stops the session from refreshing its token, but an access token already issued keeps working until it expires. Logout behaves the same way. Cutting access at once would mean checking the session in the database on every request.
- **The list may include stale sessions.** The new code doesn't filter by age, so a session whose refresh token has expired can still appear as active.

If you expected this ticket to be unimplemented, check that you're on the right branch. I can also add an end-to-end test for the two endpoints if you like.