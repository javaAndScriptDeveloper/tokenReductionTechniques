`orders(where: {customerNote: ...})` now works with both `eq` and `oneOf`. It's committed as `f660fa5e6` on a new branch, `filter-orders-by-customer-note`, because you were on a detached HEAD.

**What changed**
- The filter is in `saleor/graphql/order/filters.py`, marked "Added in Saleor 3.24", and `schema.graphql` is regenerated.
- I added migration `order/0229`, which builds an index on `customer_note` concurrently, as the repo requires for new filters. It's a **hash** index rather than the usual B-tree, because a very long note would make a B-tree reject the order when it's saved.
- I added a changelog entry.

**Behaviour support staff should know:** matching is exact and case-sensitive. `eq: "Leave at the"` won't find "Leave at the door". That's how `StringFilterInput` behaves; if they need to search for part of a note, that would be a separate change.

**Verification**
- The 8 new test cases failed before the filter existed. All 302 tests in `test_order_with_where.py` pass now; I didn't run the rest of the test suite.
- On the test database, with sequential scans turned off, both `eq` and `oneOf` used the new index.
- Ruff and mypy pass on the code I changed, and there are no model changes left without a migration.

**Your local database was changed.** I ran `migrate order` against `saleor_baseline` (the one in `DATABASE_URL`), and it failed partway with `No installed app with label 'contenttypes'`. It left 20 `sites`, `site` and `product` migrations applied and 15 tables. All its migration records date from that run, so it appears to have been empty before. I haven't dropped anything. If you want it empty again, recreate the database.

I used 3.24 for the version note because `pyproject.toml` says `3.24.0-a.0`, although the latest git tag here is only `3.21.0-a.0`.