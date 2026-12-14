The paginated owner search was already implemented on this branch, in commit `c997595`, so I changed no code. I compared it with each requirement and ran the module's tests: 24 passed, 0 failed (16 of them for the search endpoint), and the build succeeded.

| Requirement | How it's met |
|---|---|
| Optional `lastName`, case-insensitive prefix | `findByLastNameStartingWithIgnoreCase`, with an empty default; tests show `%` and `_` are matched literally |
| `page` default 0, `size` default 20, limited to 1–100 | Bean validation on the request parameters; out-of-range values return 400 |
| Sorted by last name, then first name | Also sorted by `id`, so owners with identical names stay in a stable order across pages |
| Response shape | The `OwnerPage` record; a test checks the owner JSON against `GET /owners/{id}` |
| `GET /owners` unchanged | The commit leaves that method as it was |
| Filtering and paging in the database | A Spring Data `Pageable` query |

`page` also has an upper limit (21474836) that the ticket didn't ask for. It prevents the row offset from overflowing, and larger values return 400.

Two performance points could matter with thousands of owners. Neither breaks a requirement, and I haven't measured either:

- **Pets are loaded separately:** `Owner.pets` is loaded eagerly, so each page runs extra queries for its owners' pets, more at `size=100`. Setting a Hibernate batch size would reduce them.
- **Last-name index:** the case-insensitive match applies `upper()` to the column, so the existing `last_name` index probably isn't used for filtering. That's likely fine at a few thousand rows.