The ticket was already implemented and committed on this branch (`f660fa5e6`, "Add customerNote filter to orders where input"), so I checked that commit instead of writing it again. I changed nothing.

**What the commit contains**
- A `customerNote: StringFilterInput` filter on `OrderWhereInput` in `saleor/graphql/order/filters.py`. It supports `eq` and `oneOf` and uses the same helper as `voucherCode`.
- A description with "Added in Saleor 3.24", which matches the current version, `3.24.0-a.0`.
- An updated `schema.graphql` and a CHANGELOG entry.
- Parametrized tests covering `eq`, `oneOf`, exact matching, empty string, null and empty inputs.
- A hash index on `Order.customer_note`, built concurrently in migration `0229`. The commit message says a B-tree would reject very long notes on write.

**Checks run now**

| Check | Result |
|---|---|
| `test_order_with_where.py` | 302 passed |
| `makemigrations --check` | no changes detected |
| Generated schema against `schema.graphql` | in sync |
| `ruff check` and `ruff format --check` on the changed Python files | clean |

**Behaviour support staff should know**
- Matching is exact and case-sensitive, so searching for part of a note returns nothing. The ticket asks only for `eq` and `oneOf`. If staff need to find a phrase inside a note, that would be a separate feature needing a different kind of index.
- `{eq: ""}` returns orders with no note, while `{eq: null}`, `{}` and `oneOf: []` return no orders.

I didn't run `EXPLAIN ANALYZE` on a large dataset, so I haven't confirmed that Postgres actually uses the new index, particularly for `oneOf`. The `filter-benchmark` skill can check that if you want.