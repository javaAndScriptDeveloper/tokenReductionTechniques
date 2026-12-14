The ticket was already implemented in commit `8619779` on `feat/auth-sessions`, so I changed nothing. I reviewed that commit's diff (excluding `graphify-out/`) against your requirements and found no gaps.

| Requirement | Where it is |
|---|---|
| `GET /api/v1/auth/sessions`: JWT-protected, marks the current session, no hash | `auth.controller.ts`, `AuthService.findSessions` |
| `DELETE /api/v1/auth/sessions/:id`: 204, or 404 for a missing or another user's session | `AuthService.revokeSession` |
| `findByUserId` in the repository (relational and document) and service | both `session.repository.ts` implementations, `session.service.ts` |
| Swagger decorators and response DTO | `session-response.dto.ts` |
| Unit tests | `auth.controller.sessions.spec.ts`, `session.service.spec.ts` |

I ran the checks just now:
- **Type check:** `npx tsc --noEmit -p tsconfig.json` exits 0.
- **Tests:** `npm test` passes, 8 tests in 2 suites.
- **Lint:** `npm run lint` reports no errors.

Before this goes to Security:
- **Revoking isn't instant.** The revoked device can't refresh its token, but an access token it already holds keeps working until it expires. Logout behaves the same way. If Security expects immediate cut-off, the JWT strategy would have to check the session on every request.
- **Users can revoke their current session.** The ticket doesn't forbid it, and it has the same effect as logging out.
- **No real database was exercised.** The tests mock the session layer, so neither the PostgreSQL nor the MongoDB query has been run by these checks. I didn't run the end-to-end tests.