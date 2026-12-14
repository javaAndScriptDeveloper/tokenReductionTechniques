Ticket: let users see and revoke their active sessions

Security asked for a "devices" screen. Implement it in the API:

- `GET /api/v1/auth/sessions` (JWT-protected) returns the current user's sessions
  (id, createdAt, updatedAt; never the session hash), and marks which one is the current session.
- `DELETE /api/v1/auth/sessions/:id` (JWT-protected) revokes one of the current user's sessions.
  Returns 204. Revoking a session that does not exist or belongs to another user returns 404.
- Add `findByUserId(conditions: { userId: User['id'] }): Promise<Session[]>` to `SessionRepository`
  and implement it in BOTH persistence variants (relational and document), and expose it as
  `SessionService.findByUserId(conditions)`.
- Follow the existing project conventions (controllers, DTOs, Swagger decorators, both database variants).
- Add unit tests for the new service/controller logic. `npx tsc --noEmit -p tsconfig.json` and `npm test` must pass.
