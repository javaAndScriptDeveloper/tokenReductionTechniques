`orders(where: { customerNote: ... })` now works with both `eq` and `oneOf`, backed by `Order.customer_note`. I haven't committed the changes.

**Changes**
- `saleor/graphql/order/filters.py`: the new `customerNote` filter, built the same way as `userEmail` and marked "Added in Saleor 3.24".
- `saleor/graphql/schema.graphql`: regenerated.
- `test_order_with_where.py`: six new test cases covering `eq`, `oneOf`, an empty `oneOf`, a `null` filter, `eq: null` and a note that matches nothing.
- `CHANGELOG.md`: one line under "GraphQL API".

**Checks**
- The new tests failed with "Unknown field" before the change.
- The order and draft order `where` test files now pass (487 tests).
- The schema matches the generated output, and ruff lint and format checks pass.
- mypy reports one error at `test_order_with_where.py:185` (a missing type annotation on `variables`). That line isn't part of my change, so I left it.

**Behaviour support staff should know about**
- **Exact matches only:** matching is case-sensitive and needs the whole note, so searching "door" won't find "Leave at the door". `StringFilterInput` only offers `eq` and `oneOf`, so partial matching would be a separate change.
- **No index:** `customer_note` isn't indexed, so on a large orders table this filter may be slow, especially when few orders match. I haven't measured it. If it matters, the next step is to benchmark it and, if needed, add an index concurrently in its own migration.

The filter is only on `orders`, as the ticket asked, not on draft orders.