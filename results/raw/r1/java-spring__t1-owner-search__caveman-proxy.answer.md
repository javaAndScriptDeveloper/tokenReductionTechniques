`GET /owners/search` is in place, and `./mvnw -pl spring-petclinic-customers-service test` passes (14 tests, 0 failures). I haven't committed anything.

- **Query:** `OwnerRepository.searchByLastNamePrefix` runs a JPQL query with a case-insensitive `LIKE` on the last name, plus a `Pageable`. Filtering, sorting and paging all happen in the database.
- **Endpoint:** `OwnerResource.search` takes `lastName`, `page` and `size`. `page` has to be 0 or more. `size` defaults to 20 and has to be 1–100, otherwise you get HTTP 400. `GET /owners` is unchanged.
- **Response:** the new `OwnerPage` record has exactly the fields from the ticket. I used my own record rather than serializing Spring's `Page`, so the JSON shape doesn't depend on Spring Data.
- **Wildcards:** `%`, `_` and `\` in `lastName` are escaped, so a search for `a_b` matches only literal `a_b`.
- **Tie-break:** I added `id` as a third sort key after last and first name, so pages stay stable when two owners share both names.
- **Sort case:** HSQLDB sorts case-sensitively, so `ZZalpha` comes before `Zzbee`. The ticket doesn't specify case-insensitive sorting, so I left it.
- **Tests:** `OwnerResourceTest` covers the response shape, the defaults, wildcard escaping, and 400s for `size=0`, `size=101` and `page=-1`. `OwnerRepositoryTest` runs against HSQLDB and covers prefix matching, ordering, paging, an empty prefix, and literal `%` and `_`.
- **Workflow:** I wrote the tests after the implementation, not before. The ticket didn't need OpenSpec, so I skipped it.