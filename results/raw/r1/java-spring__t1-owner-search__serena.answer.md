I added `GET /owners/search` to the customers service. The module's tests pass (25 of 25, 17 of them new), and `GET /owners` is unchanged. The work is committed as `8099ae8` on a new branch, `owner-search-pagination`, and nothing is pushed.

**What it does**
- It matches last-name prefixes case-insensitively, and filters, sorts and pages in the database query.
- It returns `content`, `page`, `size`, `totalElements` and `totalPages`, with each owner in the same shape as `GET /owners/{id}`.
- `%` and `_` in `lastName` are treated as ordinary characters, not wildcards.

**Choices I made where the ticket didn't say**
- A negative `page`, or one too large for the database offset, returns 400 instead of a server error.
- Owners with identical names are also sorted by id, so they can't repeat or go missing between pages.
- An empty `lastName` behaves the same as leaving it out.

**Performance points to check before relying on it at scale**
- **Pet loading:** `Owner.pets` is loaded eagerly, so I expect extra queries for each owner on a page, up to 100 owners at the maximum size. I didn't measure this. If search feels slow, batch-loading pets is the first thing I'd try.
- **Index use:** the case-insensitive match compares upper-cased values, which will probably bypass the `last_name` index. That should be fine for thousands of owners.
- **MySQL:** the tests ran only against the built-in HSQLDB database, not MySQL.

The search screen still calls the old endpoint as far as this change goes; I didn't touch any frontend code. The commit is co-authored as "Claude Opus 5" because your CLAUDE.md says to, though this session ran on Sonnet 5.5. The superpowers skills your CLAUDE.md names aren't installed here, so you may want to check that setup.