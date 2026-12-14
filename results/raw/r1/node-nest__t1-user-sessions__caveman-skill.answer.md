Both endpoints done: `GET /api/v1/auth/sessions` and `DELETE /api/v1/auth/sessions/:id`. `findByUserId` added to both DB variants and `SessionService`. Not committed.

**Security note for the ticket owner:** revoking a session does not cut off access immediately. The revoked device's access token keeps working until it expires (15m in the example env), because the JWT strategy does not check the session in the database. During that time it can still call these endpoints, including revoking other sessions. I confirmed that a revoked token can still list sessions. From reading the code, refresh is blocked after revocation, but I did not test that. If "revoke" must take effect at once, the JWT guard needs a session lookup on each request; that is a design decision, so I did not change it.

Checks:
- `tsc`, `npm test` (8 tests), `eslint src`, build: pass.
- Live run on throwaway Postgres: list marks current session; own revoke 204; repeat, foreign, unknown, `abc` all 404; no token 401.
- MongoDB variant: type-checks, **never run** against real DB (no local Mongo image).

Choices made:
- Delete looks up id only among caller's own sessions. Foreign and missing ids look identical, bad ids give 404 not cast error.
- Revoking current session allowed; acts like logout.
- List may include sessions whose refresh token already expired; nothing cleans them up.
- Controller spec mocks DB config, since no `.env` here.