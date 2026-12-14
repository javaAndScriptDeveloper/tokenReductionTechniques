The ticket is already implemented on `owner-search-pagination`, in commit `387aa68`. I checked it against each requirement and found nothing that needs changing, so I haven't edited or committed anything.

I ran `./mvnw -pl spring-petclinic-customers-service test`: 19 tests, 0 failures, 0 errors, build successful.

| Requirement | How it's met |
|---|---|
| Optional `lastName`, case-insensitive prefix match | `findByLastNameStartingWithIgnoreCase`; `%` and `_` are treated as ordinary characters |
| `page` defaults to 0, `size` to 20 (1–100), otherwise 400 | Parameter validation. Negative or oversized `page` and non-numeric `size` also return 400 |
| Sorted by last name, then first name | Also by `id`, so owners with identical names stay in a stable order across pages |
| Response shape | `OwnerPage` record, with owners serialised as they are elsewhere |
| `GET /owners` unchanged | Its code isn't touched |
| Filtering and paging in the database | A `Pageable` query, with no filtering in memory |

These don't block the ticket, but matter with thousands of owners. The tests use only HSQLDB, so the MySQL points come from reading the code and schema:

- **Extra queries per page:** `Owner.pets` is loaded eagerly, so I expect at least one more query per owner returned, up to 100 or so on a full page. Batch fetching would reduce this.
- **Index use:** ignoring case normally wraps `last_name` in `upper()`, so the existing index probably won't be used for the search. That is likely fine at a few thousand rows.
- **Sort order:** capitalisation may sort differently on HSQLDB (case-sensitive by default) and MySQL (usually case-insensitive). For example, "de Vries" could land after "Zimmer" on one and not the other.