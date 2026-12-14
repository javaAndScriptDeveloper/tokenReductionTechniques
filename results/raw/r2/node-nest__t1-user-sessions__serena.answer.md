The ticket is already implemented on this branch, in commit `e86ceaa`, so I didn't change any code. I checked that commit against each requirement:

| Requirement | Status |
|---|---|
| `GET /api/v1/auth/sessions`, JWT-protected, marks the current session | Done (`isCurrent`) |
| Never returns the session hash | Done. The response is built field by field, and a unit test checks it. |
| `DELETE /api/v1/auth/sessions/:id` returns 204 | Done |
| 404 for a missing session or another user's | Done. The lookup only searches the caller's own sessions. |
| `findByUserId` in the repository, both database variants and the service | Done |
| DTO, Swagger decorators, unit tests | Done |

I ran the checks just now: `npx tsc --noEmit -p tsconfig.json` exits 0, `npm test` passes (7 tests in 3 suites), and `npm run lint` reports no errors. I didn't run the end-to-end tests, so neither endpoint has been exercised against a real PostgreSQL or MongoDB.

**Tell Security before this ships:**
- **Revoking doesn't cut off access immediately.** It stops token refresh, but an access token already issued keeps working until it expires, because `jwt.strategy.ts` doesn't look up the session. Logout behaves the same way. If "revoke" must take effect at once, every authenticated request would need a session lookup.
- **The list may include dead sessions.** I saw nothing in the session code that removes a session when its refresh token expires, so old logins can still show as active.
- **A "devices" screen has little to show.** Sessions store no device, browser or IP details, so users only get timestamps to tell them apart. Adding those means new fields in both database variants, which goes beyond this ticket.

If you want any of these addressed, I'd start with immediate revocation, since it has the biggest security effect.