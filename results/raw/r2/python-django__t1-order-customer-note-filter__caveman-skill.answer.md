`orders(where: {customerNote: ...})` filter added, with `eq` and `oneOf`. All 302 tests in `test_order_with_where.py` pass, and pre-commit passes, schema check included. New tests failed before implementation.

Changes:
- `saleor/graphql/order/filters.py`: `customer_note` filter on `OrderWhere`, marked `ADDED_IN_324` (version from `pyproject.toml`; latest git tag says 3.21, looks stale).
- `saleor/graphql/schema.graphql`: regenerated.
- `test_order_with_where.py`: 8 cases (match, no match, partial text, null, empty).
- `CHANGELOG.md`: one line under GraphQL API.

Behaviour to tell support:
- Exact, case-sensitive match on whole note. "Leave" does not find "Leave at the door". For "find by words in note", need different filter or search.
- `eq: null` returns nothing. `eq: ""` should return orders with no note (untested).

Not done:
- `draftOrders` filter unchanged; ticket only asked `orders`.
- No DB index on `customer_note`, so filter may be slow on big order table. Not benchmarked.
- Not committed.