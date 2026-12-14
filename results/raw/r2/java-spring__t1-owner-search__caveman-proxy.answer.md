`GET /owners/search?lastName=&page=&size=` is in place, and `./mvnw -pl spring-petclinic-customers-service test` passes (16 tests, 0 failures).

- **Query:** `OwnerRepository` gets `findByLastNameStartingWithIgnoreCase(prefix, Pageable)`. The filtering, sorting and paging all run in the database query, and Spring Data escapes `%` and `_` in the prefix.
- **Defaults:** An omitted `lastName` defaults to the empty prefix, which matches every owner. This avoids a nullable-parameter query.
- **Validation:** The endpoint is in `OwnerResource`, with `page` at least 0 and `size` from 1 to 100 (default 20). A violation returns 400.
- **Sort order:** Results sort by last name, then first name, then `id`. I added `id` so owners with the same name keep a stable order across pages.
- **Response:** A new `OwnerPage` record returns `content`, `page`, `size`, `totalElements` and `totalPages`. Each owner in `content` has the same shape as `GET /owners/{id}`.
- **Existing endpoint:** `GET /owners` is untouched, and a test covers it.

**Tests:**
- `OwnerResourceTest` covers the response shape, the defaults, 400 for out-of-range values (`size` 0, 101 and -1, `page` -1), the size boundaries 1 and 100, and `GET /owners`.
- `OwnerRepositorySearchTests` runs against the seeded HSQLDB. It checks case-insensitive prefix matching, ordering, that infix and `%` don't match, and that paging works in the database.

**Pets load separately:** `Owner.pets` is `EAGER`, so each owner on a page triggers a separate pets query, at most 100 per request. The pagination itself is still done in the database. If this becomes slow, the fix is an entity graph or batch fetching on that query.

I didn't write the spec/OpenSpec artifacts, and nothing is committed.