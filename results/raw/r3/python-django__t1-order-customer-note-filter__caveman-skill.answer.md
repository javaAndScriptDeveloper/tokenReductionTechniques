`orders(where:)` now takes `customerNote` filter (`eq`, `oneOf`), backed by `Order.customer_note`. All 1043 tests in `saleor/graphql/order/tests/queries/` pass. Pre-commit on changed files passes, including mypy and schema check. New tests failed before fix with `Unknown field`.

Changes:
- `saleor/graphql/order/filters.py`: new field on `OrderWhere`.
- `schema.graphql`: regenerated.
- `test_order_with_where.py`: 7 cases (`eq`, `oneOf`, empty/null input, unknown note).
- `CHANGELOG.md`: one line under GraphQL API.

Not committed.

Check before merge:
- **Exact match only.** `StringFilterInput` has no "contains", so staff must type whole note, same case. If support wants to search part of note, that needs different design (order search, or new input type).
- **No index on `customer_note`.** Filter used alone may scan big part of orders table. Exact-match index on free text worth adding only if usage justifies it; needs concurrent migration.
- **Scope:** `OrderWhereInput` only. Draft order and customer's own order filters unchanged.
- **Version:** stamped "Added in Saleor 3.24" from `pyproject.toml` (`3.24.0-a.0`). Latest git tag is stale (`3.21.0-a.0`), so not used.