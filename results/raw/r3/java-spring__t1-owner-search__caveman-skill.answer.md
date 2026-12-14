Ticket already done in commit `8d3e157` on `feature/owner-search`. I changed nothing. Ran `./mvnw -pl spring-petclinic-customers-service test`: 18 tests, 0 failures, `BUILD SUCCESS` (10 are in `OwnerSearchTest`).

Checked against spec:
- **Endpoint:** `GET /owners/search` with `lastName`, `page`, `size`. Defaults 0 and 20.
- **Matching:** case-insensitive prefix. `%` treated literally, tested.
- **Bad input:** `size` outside 1–100 gives 400. Negative or overflowing `page` also 400.
- **Sorting:** last name, first name, then `id`, so ties stay stable across pages.
- **Response:** `content`, `page`, `size`, `totalElements`, `totalPages`.
- **DB paging:** repository method takes `Pageable`, so filter and page run in query.
- **`GET /owners`:** unchanged.

Two limits worth knowing, neither covered by tests on MySQL:
- **Sort order can differ by DB:** HSQLDB schema compares case-sensitively, so `Zeta` sorts before `adams`. MySQL default collation normally ignores case. If front office needs same order everywhere, sort on lower-cased names.
- **Index likely unused:** `IgnoreCase` wraps `last_name` in `upper()`, so index on `last_name` probably skipped. Fine for thousands of owners. If slow on MySQL, drop `IgnoreCase` and rely on case-insensitive collation, but HSQLDB then needs `VARCHAR_IGNORECASE`.