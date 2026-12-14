The ticket was already implemented in your last commit, `c997595`, so I changed nothing. I checked it against each requirement and ran the module's tests: 24 passed, 0 failed, including 16 in `OwnerSearchTest`.

| Requirement | Status |
|---|---|
| `GET /owners/search` with optional, case-insensitive `lastName` prefix | Met. `%` and `_` are matched as literal characters. |
| `page` defaults to 0; `size` defaults to 20 and must be 1–100, else 400 | Met. A negative or very large `page` also returns 400. |
| Sorted by last name, then first name | Met, with `id` as a final tie-breaker so pages stay stable. |
| Response shape, with owners as in `GET /owners/{id}` | Met |
| `GET /owners` unchanged | The commit doesn't touch its code. |
| Filtering and paging in the database | Met. The SQL log shows `where`, `order by`, `offset` and `fetch first`, plus a separate count query. |

Two performance points matter with thousands of owners. Neither breaks the ticket:

- **One pet query per owner:** pets are loaded eagerly, so a page runs an extra query for each owner returned, up to 100 at the largest size. Batch fetching (for example `@BatchSize` on `Owner.pets`) would reduce this.
- **The last-name index probably isn't used:** the query compares `upper(last_name)`, which an ordinary index on `last_name` can't serve. Fixing that depends on the database: a functional index, or relying on a case-insensitive collation and dropping `upper()`.

I'd take on the pet queries first if the search screen still feels slow. I can make that change if you like.