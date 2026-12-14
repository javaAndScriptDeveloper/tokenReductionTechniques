The ticket is already implemented on `feat/auth-sessions`, in commit `d69c58a` ("let users list and revoke their active sessions"), so I didn't change or commit anything. I compared it with each requirement and reran the checks.

| Requirement | Status |
|---|---|
| `GET /api/v1/auth/sessions`, JWT-protected, returns `id`, `createdAt`, `updatedAt`, marks the current session (`isCurrent`), no hash | Done. Fields are mapped one by one, so neither `hash` nor `user` can get into the response. |
| `DELETE /api/v1/auth/sessions/:id` returns 204, or 404 for a missing or foreign session | Done. The id is only looked up among the caller's own sessions. |
| `findByUserId` in the repository (relational and document) and in `SessionService` | Done |
| Swagger decorators, response DTO, project conventions | Done |
| Unit tests | Present for the service, controller and both repositories |

**Checks run now:**
- `npx tsc --noEmit -p tsconfig.json` passes.
- `npm test` passes: 11 tests in 3 suites.
- ESLint on `src/auth` and `src/session` is clean.

**Refresh after revocation:** from reading the code, a revoked session can't refresh in either database. In the relational variant the update by hash can still match the soft-deleted row, but the read that follows skips deleted rows, so the request gets a 401.

**To tell Security:** revoking a session doesn't cut off access immediately. The JWT strategy doesn't check the session in the database, so that device's current access token keeps working until it expires. Only refreshing is blocked right away. If "revoke" has to take effect instantly, the strategy would need a session lookup on every authenticated request. That goes against the project's current stateless design, so I'd treat it as a separate decision.

**Not verified:** the tests use mocks, and I didn't run the endpoints or the e2e suite against PostgreSQL or MongoDB. An end-to-end run of list, revoke and then refresh on both databases is worth doing before release.