Added `GET /owners/search`. `./mvnw -pl spring-petclinic-customers-service test` passes: 18 tests, 0 failures, 10 of them new. New tests failed before implementation (except those expecting 400 or old `GET /owners`, which passed already). Committed `8d3e157` on new branch `feature/owner-search` (HEAD was detached), not pushed.

- Prefix match ignores case; filter and paging run in DB. `%` and `_` treated as literal text (`%` tested).
- Sort: last name, first name, then `id`, so same-name owners stay in stable order across pages.
- HTTP 400 for `size` outside 1–100. Also for negative `page`, or `page` so big row offset overflows int.
- Empty `lastName=` matches owners with any non-null last name.

Limits:
- Tests use HSQLDB only; MySQL not run.
- Pets still load eagerly, so each page runs extra pet queries (bounded by `size`).
- `UPPER(last_name)` matching likely can't use `owners_last_name` index. Check query plan on real data if search slow.
- `superpowers:*` skills from your instructions not available here; did test-first and verification by hand.