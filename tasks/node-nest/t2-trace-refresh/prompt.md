Do not change any code. This is an investigation task.

Security review question: explain exactly how refresh tokens work in this API.
Trace `POST /api/v1/auth/refresh` end to end: how the refresh token is validated, how the session is
looked up and checked, how session rotation works (what is stored, what changes on each refresh),
how new tokens are produced, and what logout does to the session.

Answer with a concise written explanation that names the concrete classes, strategies, guards and
methods involved, and state whether a stolen, already-used refresh token can be replayed.
