`GET /owners/search?lastName=<prefix>&page=<n>&size=<n>` is in place, and `./mvnw -pl spring-petclinic-customers-service test` passes (14 tests, 0 failures). I ran Maven with `-o` (offline). I didn't start the full service or call the endpoint over HTTP.

**What changed**
- **Query (`OwnerRepository`):** I added `findByLastNameStartingWithIgnoreCase(String, Pageable)`. The database does the prefix filter, the sort and the paging. An empty prefix matches every owner, so a missing `lastName` needs no special case. Spring Data escapes `%` and `_` in the prefix, so a search for `%` matches nothing.
- **Endpoint (`OwnerResource`):**
  - `page` defaults to 0 and must be at least 0.
  - `size` defaults to 20 and must be 1–100.
  - Results are sorted by last name, then first name, ascending.
  - A bad `page` or `size` returns HTTP 400.
  - `GET /owners` is untouched.
- **Response (`OwnerPage`):** a small record with `content`, `page`, `size`, `totalElements` and `totalPages`. I used it instead of serializing Spring's `Page` directly, so the JSON shape doesn't depend on Spring's internals. Each owner in `content` has the same shape as `GET /owners/{id}`.

**Tests**
- `OwnerResourceSearchTest` checks the JSON shape, the defaults, the sort passed to the repository, and the 400s for `size=0`, `size=101` and `page=-1`.
- `OwnerRepositoryTest` runs against the seeded HSQLDB data. It covers case-insensitive prefix matching, ordering, page counts and wildcard escaping.
- I didn't write the tests before the code. The web test failed to compile at first because the repository method didn't exist yet. I wrote the repository test and the implementation after that, so the repository test never ran red.
- `OwnerRepositoryTest` uses `@SpringBootTest` because the `@DataJpaTest` support jar isn't in the local Maven repository. That avoided adding a dependency.

I didn't commit anything.