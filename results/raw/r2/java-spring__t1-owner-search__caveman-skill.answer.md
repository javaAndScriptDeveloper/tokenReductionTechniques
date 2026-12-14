Feature already done on `feature/owner-search` (commit `8d3e157`). I changed no code. Module tests ran now: 18 pass, 0 fail (10 in `OwnerSearchTest`), `BUILD SUCCESS`.

Ticket check:
- `GET /owners/search`: `lastName` optional, prefix match ignores case. `page` default 0, `size` default 20.
- `size` outside 1–100 or negative `page` → 400. Huge `page` that overflows offset also → 400.
- Sort: `lastName`, `firstName`, then `id` so duplicate names don't shift between pages.
- Response fields match ticket. Filter and paging run in DB.
- `GET /owners` unchanged.

Performance limits, matter with thousands of owners (from code, not measured):
- `Owner.pets` is `EAGER`, so each page fires extra queries for pets, up to about one per owner. Batch fetching (`@BatchSize`) would cut that.
- Case-insensitive match likely wraps `last_name` in `upper()`, so plain index on that column won't help. MySQL case-insensitive collation could drop the `upper()`, but HSQLDB would then need own handling.

Neither required by ticket. Say if want either fixed.