Ticket: paginated owner search in customers-service

The front office now has thousands of owners, so `GET /owners` (returns everything) is too slow for the
search screen. Add a new endpoint to `spring-petclinic-customers-service`:

`GET /owners/search?lastName=<prefix>&page=<n>&size=<n>`

- `lastName` is optional. When present, match owners whose last name starts with the value, case-insensitive.
- `page` is 0-based, default 0. `size` defaults to 20 and must be between 1 and 100; out of range -> HTTP 400.
- Results are sorted by last name, then first name, ascending.
- Response body (JSON object):
  `{ "content": [ <owner JSON, same shape as GET /owners/{id}> ], "page": <n>, "size": <n>, "totalElements": <n>, "totalPages": <n> }`
- The existing `GET /owners` endpoint must keep working unchanged.
- The filtering and paging must happen in the database query, not in memory.
- Add tests for the new endpoint. The module's test suite must pass:
  `./mvnw -pl spring-petclinic-customers-service test`
