`orders(where: {customerNote: ...})` now works with `eq` and `oneOf`, backed by `Order.customer_note`. The 6 related tests pass (3 new, 3 existing `userEmail` tests). `ruff check` is clean, and `ruff format` reformatted `filters.py`, so I didn't re-run the tests after that. `makemigrations --check` reported no changes.

- **Filter:** `filter_where_customer_note` and a `customer_note` field on `OrderWhere` in `saleor/graphql/order/filters.py`. They reuse `filter_where_by_value_field`, the same helper `userEmail` uses. The field is tagged `ADDED_IN_324`, since main is `3.24.0-a.0`.
- **Schema:** I regenerated `saleor/graphql/schema.graphql`. The only change is the new `customerNote` input field. The `graphql_schema` command in `saleor/graphql/CLAUDE.md` doesn't exist. The real one is `get_graphql_schema`, so that doc is stale.
- **Index:** I added migration `0229_order_customer_note_idx.py` with `AddIndexConcurrently`, per the "adding new filter" rule in `saleor/graphql/CLAUDE.md`. The index is a `HashIndex` on `customer_note`, declared in `Order.Meta.indexes`.
- **Tests:** three in `saleor/graphql/order/tests/queries/test_order_with_where.py`, covering `eq`, `oneOf` and `eq: null`.

The rule's example uses a B-tree, but `customer_note` is unbounded text. A B-tree entry over about 2.7 KB would make order creation fail on a long note. A hash index handles equality, which is all `eq` and `oneOf` need.

I didn't run the migration against a real database, and the tests ran with `--reuse-db`. I also haven't checked the query plan on a large dataset (the `filter-benchmark` skill covers that). I didn't commit.