I added `GET /owners/search` to customers-service. The module's test suite passes (19 tests, 0 failures), including 11 new cases that run against the embedded HSQLDB. `GET /owners` is unchanged.

**Behaviour**
- `lastName` is a case-insensitive prefix match, and `%` and `_` are treated as ordinary characters.
- Results are sorted by last name, then first name. I added `id` as a final tie-breaker so owners with identical names can't shift between pages.
- Filtering and paging happen in the database query.
- A `size` outside 1–100 returns 400.

**Choices beyond the ticket**
- A negative `page` also returns 400.
- So does a `page` above about 21 million, which would otherwise overflow the database offset and cause a 500.

**Things to check**
- **Search speed on MySQL:** the case-insensitive match applies `upper()` to `last_name`, so the existing index on that column won't be used. That should be fine for thousands of owners. If it gets slow, you could rely on MySQL's case-insensitive collation instead.
- **Pets loading:** each owner's pets are still loaded with extra queries, as the existing `Owner` mapping does. Page size limits how many.
- **MySQL not tested:** the tests only ran on HSQLDB.

The work is committed as `387aa68` on a new branch, `owner-search-pagination`, because HEAD was detached; nothing is pushed. The commit's co-author line says Claude Opus 5, as your `CLAUDE.md` specifies, although I'm Sonnet 5.5.

The superpowers skills your instructions mention aren't available in this session, so I wrote the failing tests first and ran the suite myself. The Java test skill expects a `BaseUnitTest` class this project doesn't have, so I followed only its naming style and, in part, its given/when/then layout.