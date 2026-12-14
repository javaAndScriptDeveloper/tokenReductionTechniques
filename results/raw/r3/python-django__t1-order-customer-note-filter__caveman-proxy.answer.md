`orders(where: {customerNote: ...})` now works with both `eq` and `oneOf`, filtering on `Order.customer_note`. The two new tests and the existing `userEmail` filter tests pass (5 passed). I didn't run the full order test suite. I also didn't watch the new tests fail before adding the filter, so I skipped the test-first step.

- **Filter:** I added `filter_where_customer_note` and a `customer_note` field on `OrderWhere` in `saleor/graphql/order/filters.py`. It reuses `filter_where_by_value_field`, the same helper `userEmail` uses.
- **Draft orders:** `draftOrders(where:)` has no `customerNote` filter, because the ticket only asked for `orders`.
- **Schema:** The field is stamped `Added in Saleor 3.24`, since `pyproject.toml` is at 3.24.0-a.0. `saleor/graphql/schema.graphql` is regenerated, and the diff is only the new `customerNote` field.
- **Tests:** Two tests sit next to the other `where` tests in `saleor/graphql/order/tests/queries/test_order_with_where.py`. One covers `eq` and one covers `oneOf`. Each asserts the exact matching order numbers.
- **Changelog:** I added a line under 3.24 → GraphQL API in `CHANGELOG.md`, which you didn't ask for.
- **Lint:** `ruff check` and `ruff format --check` pass on `saleor/graphql/order`.

Matching is exact and case-sensitive, like `userEmail`. It isn't a substring or text search, so staff need the full note text.

I haven't committed anything.