The `customerNote` filter was already in place, committed at HEAD as `5261217c4`, so I didn't change any files.

**What that commit covers:**
- `OrderWhere.customer_note` in `saleor/graphql/order/filters.py`, using `StringFilterInput` (`eq` and `oneOf`) on `Order.customer_note`, with an `ADDED_IN_324` description. That matches the current `3.24.0-a.0` version.
- The matching field in `schema.graphql`.
- A parametrized test with 9 cases in `test_order_with_where.py`.
- A CHANGELOG entry.

**Checks I ran:**
- The 9 `customer_note` tests pass, as does the whole `test_order_with_where.py` file (303 passed).
- A freshly generated schema is identical to the committed `schema.graphql`.

**Things support staff might notice:**
- **Exact match only:** `eq` and `oneOf` are case-sensitive and match the whole note, so "Leave at" won't find "Leave at the door". If staff need to search for part of a note, that would be a separate change to the order search or a new filter operator.
- **Empty notes:** `{eq: ""}` returns orders with no note.
- **Performance:** I found no index on `customer_note` in the model field, so on a large orders table this filter may be slow, especially without other filters such as a date range. The `filter-benchmark` skill can measure that if it matters.

The filter is only on `orders(where:)`, as the ticket asked, not on draft orders or customers' own order lists.