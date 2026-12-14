Both endpoints are in place, but I haven't run them against a real database. `npx tsc --noEmit -p tsconfig.json` is clean, and `npm test` passes (2 suites, 7 tests). ESLint is clean on `src/auth` and `src/session`. The two repository `findByUserId` implementations (TypeORM and Mongoose) are type-checked only, with no tests. I didn't commit anything.

**Endpoints** (in `auth.controller.ts`, JWT-protected like `me` and `logout`)
- **`GET /api/v1/auth/sessions`** returns `{ id, createdAt, updatedAt, current }` for each of the user's sessions. `current` is true for the session in the caller's JWT. The response DTO is built field by field, so the hash can't leak.
- **`DELETE /api/v1/auth/sessions/:id`** returns 204 on success.

**Layers**
- **Repository:** `SessionRepository.findByUserId({ userId })` is abstract. The relational version filters on `user.id` and skips soft-deleted rows. The document version filters on `user`.
- **Service:** `SessionService.findByUserId` passes straight through to the repository.
- **Auth service:** `AuthService.findSessions` and `AuthService.revokeSession` hold the logic, and `dto/session-response.dto.ts` defines the response shape.
- **Ownership check:** `revokeSession` looks the id up among the caller's own sessions. A session that doesn't exist and one that belongs to another user both give the same 404 (`sessionNotFound`), so a caller can't tell them apart. I did this instead of adding a find-by-id-and-user method that would only be used here.
- **Id comparison:** ids are compared as strings, since they're numbers in the relational variant and strings in the document one.

**Tests** are in `src/auth/auth.sessions.spec.ts` and `src/session/session.service.spec.ts`. They cover the following:
- the hash is never returned
- the current session is flagged, including when the id types differ
- revoking your own session works
- revoking an unknown id returns 404 and deletes nothing
- the controller and service delegate correctly

The repo had no unit tests before this, so `npm test` previously found nothing to run. The auth spec mocks `database.config`, because the domain classes validate the database environment variables when they're imported.

**Behaviors to know about**
- **JWT lifetime:** the JWT strategy doesn't check that the session still exists, so a revoked session's access token stays valid until it expires. Only its refresh token stops working. The strategy documents this as deliberate, so I left it alone. If Security wants revocation to take effect immediately, that's a separate change.
- **Ordering:** the list has no explicit sort order.