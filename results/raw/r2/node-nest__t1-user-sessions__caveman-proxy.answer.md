Both endpoints are in. `tsc --noEmit`, eslint on `src/auth` and `src/session`, and `npm test` (2 suites, 7 tests) all pass. I haven't run the endpoints against a real database or over HTTP, and neither repository's `findByUserId` has been exercised.

- **`GET /api/v1/auth/sessions`**: returns `{ id, createdAt, updatedAt, current }` for each of the caller's sessions, newest first. The hash is never copied into the response. `current` is true for the session the JWT came from.
- **`DELETE /api/v1/auth/sessions/:id`**: returns 204 on success. It returns 404 if the session doesn't exist, belongs to someone else, or the id is malformed.
- **Persistence**: `findByUserId({ userId })` is on `SessionRepository`, implemented in both the relational and document repositories, and exposed as `SessionService.findByUserId`.
- **DTO and Swagger**: the response DTO is `src/auth/dto/session-response.dto.ts`, with Swagger decorators on both routes, matching the other `auth` endpoints.

To revoke, the service looks the id up among the caller's own sessions instead of calling `findById`. That makes the ownership check and the 404 the same step. It also means an id like `abc` gives a 404 rather than a 500 from a Postgres or Mongo cast error. The cost is loading all of the user's sessions on each revoke, which should be a handful.

The new tests are `auth.sessions.spec.ts` (service) and `auth.controller.sessions.spec.ts` (controller). The controller spec mocks `database.config`, because the domain classes read the database type when they're imported and the environment validation fails without it.

Revoking only deletes the session, so the access JWT keeps working until it expires. That's how `logout` already behaves, and the refresh token stops working immediately.

I haven't committed anything.