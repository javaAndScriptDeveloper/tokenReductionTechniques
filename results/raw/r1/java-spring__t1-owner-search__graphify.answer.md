I added `GET /owners/search` to the customers service. The module's test suite passes (24 tests, 16 of them new), and `GET /owners` is unchanged. It's committed as `c997595` on a new branch, `feature/owner-search`, because `HEAD` was detached. Nothing is pushed.

**How it works**
- A Spring Data query, `findByLastNameStartingWithIgnoreCase`, does the filtering, sorting and paging in SQL. I checked this in the logged queries.
- Results are sorted by last name, then first name, then id. The id stops owners with identical names from repeating or going missing between pages.
- `%` and `_` in `lastName` are treated as ordinary characters, not wildcards.
- The new tests run against the seeded HSQLDB rather than a mocked repository. They weren't run against MySQL.

**One addition to the ticket:** `page` is capped at 21,474,836, and anything higher returns 400. Beyond that, the row offset can exceed what JPA accepts.

**Performance, if search still feels slow**
- **Pets:** each owner's pets are loaded eagerly, as they are elsewhere, so a page can trigger extra queries per owner. Page size limits this to 100 owners at most.
- **Index:** the case-insensitive match compiles to `upper(last_name) like upper(?)`, which can't use the `last_name` index. This should be fine for thousands of rows. On MySQL, if the column uses a case-insensitive collation, you could drop `IgnoreCase` to get the index back.

The ticket only covers the customers service, so the search screen itself still needs to be switched to the new endpoint.