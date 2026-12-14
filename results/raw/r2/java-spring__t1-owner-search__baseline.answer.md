The ticket was already implemented on this branch in commit `387aa68`, so I didn't change any code. I checked it against the requirements, and it meets them.

**Verification**
- `./mvnw -pl spring-petclinic-customers-service test`: 19 tests passed with no failures, including 11 in `OwnerSearchTest`.
- **Paging in the database:** the SQL log for a `lastName` search shows the `where`, `order by`, `offset` and `fetch first` clauses in the query, plus a separate `count(*)`.

**Requirements**
- **Search:** `lastName` is optional and matches as a case-insensitive prefix. `%` and `_` are treated as ordinary characters.
- **Paging:** the defaults are page 0 and size 20. A size outside 1–100 returns 400, and so does a negative or extremely large page number.
- **Sorting and response:** results are sorted by last name, then first name, with `id` to break ties. The response has the fields you listed.
- **Existing endpoint:** the commit leaves `GET /owners` unchanged.

**Performance limits to know about**

Neither breaks the ticket, but both matter if the search screen is still slow with thousands of owners:
- **Pets are loaded per owner.** `Owner.pets` is eagerly fetched, so I expect up to one extra query per owner on a page (up to 100). The SQL check didn't show this, because its test owners were created in the same transaction and have no pets. Batch fetching (`@BatchSize`) would reduce those queries.
- **The last-name index is probably not used.** The match compiles to `upper(last_name) like upper(?)`, which normally can't use the plain index on `last_name`. MySQL's default collations are already case-insensitive, so a query without `upper()` could use the index there. It would behave differently on HSQLDB, which the tests run on.

I'd measure with production-sized data before changing either one.