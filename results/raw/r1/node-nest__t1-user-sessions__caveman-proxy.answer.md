The two endpoints are in. `npx tsc --noEmit -p tsconfig.json` passes, and `npm test` passes with 6 tests in one new suite. ESLint is clean on `src/auth` and `src/session`. I haven't exercised the endpoints against a running database or MongoDB, so the two `findByUserId` implementations are untested beyond type-checking.

- **`GET /api/v1/auth/sessions`** returns `[{ id, createdAt, updatedAt, current }]` for the caller. The hash and user are never included, and `current` marks the session in the JWT.
- **`DELETE /api/v1/auth/sessions/:id`** returns 204 on success and 404 for a session that doesn't exist or belongs to someone else.
- **`findByUserId`** is on `SessionRepository` and implemented in both the relational and document variants. `SessionService.findByUserId` exposes it.
- **Response DTO:** `SessionResponseDto` is new, with Swagger decorators.
- **Controller and auth service:** the routes are in `AuthController`, and the logic is in `AuthService.getSessions` and `AuthService.revokeSession`.

**How revoke works:** it looks the id up among the caller's own sessions through `findByUserId`, then deletes it. That one check covers ownership and unknown ids. It also means a malformed id returns 404 instead of a 500 from a Postgres or Mongo cast error. The tradeoff is that it loads all of the user's sessions, which should be a handful per user.

**Tests:** the specs are in `src/auth/auth.sessions.spec.ts`. Importing `AuthController` pulls in `role.ts`, which validates the database env vars when it loads. The spec therefore mocks `database.config`, so `npm test` needs no `.env`.

I didn't use the superpowers skills from your CLAUDE.md, since they aren't available in this session. I also didn't write tests before the code, and I haven't committed anything.