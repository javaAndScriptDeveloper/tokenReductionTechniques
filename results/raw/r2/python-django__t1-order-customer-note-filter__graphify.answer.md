The `customerNote` filter was already in place, committed as `5261217c4` ("Add customerNote filter to orders where input"), so I didn't change anything. I checked that commit against the ticket:

| Requirement | Status |
|---|---|
| `orders(where: {customerNote: ...})` with `eq` and `oneOf`, backed by `Order.customer_note` | Done, in `saleor/graphql/order/filters.py`, the same way as `userEmail` |
| Description and version note | "Added in Saleor 3.24.", matching the project version `3.24.0-a.0` |
| `schema.graphql` in sync | A freshly generated schema is identical to the committed file |
| Tests next to the existing `where` tests | Nine cases in `test_order_with_where.py`, including no partial match, empty string, `null` and empty `oneOf` |
| Test run | `test_order_with_where.py`: 303 passed |

Before closing the ticket, check these:

- **Exact match only:** `eq` and `oneOf` match the whole note and are case-sensitive, so searching "door" won't find "Leave at the door". That is what the ticket asks for, but support staff may expect a text search. If so, it needs a separate ticket.
- **No index:** `customer_note` isn't indexed, so on a large orders table this filter may be slow, especially when used alone. If that matters, measure the query plan first, then consider adding an index concurrently in its own migration.
- **Changelog:** the entry in `CHANGELOG.md` has no PR number or author, unlike the entry above it. Add them once the PR exists.

The filter is on `orders` only; draft orders and a customer's own order list don't have it, since the ticket didn't ask for them.