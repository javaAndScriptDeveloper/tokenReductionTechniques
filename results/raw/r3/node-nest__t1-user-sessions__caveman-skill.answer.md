Ticket already done in `465e232` on this branch. Checked it, changed no code.

**Passing:**
- `npx tsc --noEmit -p tsconfig.json`
- `npm test`: 8/8
- eslint on `src/auth`, `src/session`
- Real HTTP run on throwaway Postgres and Mongo, same results on both:
  - list returns only `id`, `createdAt`, `updatedAt`, `isCurrent`; no hash
  - no JWT → 401
  - other user's, unknown and malformed id → 404; other user's session survives
  - own session → 204, repeat → 404, its refresh token → 401

My first smoke run left two app processes running and had a script bug that skipped the other-user case. Killed processes, fixed script; results above come from clean rerun.

**Tell Security:**
- **Revoke not instant.** Revoked device keeps API access until its access token expires; only refresh is blocked. `JwtStrategy` never checks session in DB. Instant cutoff needs DB lookup per request: your call, outside ticket.
- **No device info.** Sessions store no user agent or IP, so "devices" screen can only show ids and dates. User may struggle to spot unfamiliar session.

**Side finding:** relational timestamps came out 2 hours behind real UTC (my machine UTC+2, DB container UTC). Likely cause: existing `timestamp without time zone` columns. Should not occur when app and DB share UTC; check deployment timezone.