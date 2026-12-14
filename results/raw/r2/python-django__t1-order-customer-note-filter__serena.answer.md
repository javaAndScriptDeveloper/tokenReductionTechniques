`orders(where: { customerNote: ... })` now works with both `eq` and `oneOf`. The order and draft-order `where` test files pass (490 tests), `schema.graphql` matches the generated schema, and ruff is clean on `saleor/graphql/order`.

**Changes**
- `saleor/graphql/order/filters.py`: added the `customerNote` filter to `OrderWhere`, described as added in 3.24.
- `saleor/graphql/schema.graphql`: regenerated.
- `test_order_with_where.py`: added 9 cases covering `eq`, `oneOf`, no match, a blank note, and empty or `null` input. All failed with `Unknown field` before the change.
- `CHANGELOG.md`: added an entry under GraphQL API.

**Behaviour support staff should know about**
- Matching is exact and case-sensitive, so searching "door" won't find "Leave at the door". This is how `StringFilterInput` works on the other order filters. If staff need partial matches, the existing order `search` argument already indexes customer notes.
- `eq: ""` returns orders with no note.

**Left out**
- **Other queries:** draft orders and a customer's own orders don't get the filter, since the ticket only named `orders`.
- **Database index:** `customer_note` has none, so on a large orders table this filter could be slow. If it will be used often, it's worth checking the query plan and adding an index concurrently in a separate migration.

I haven't committed anything; the checkout is on a detached `HEAD`. The `superpowers` skills your instructions mention aren't available in this session, so I followed the test-first steps by hand. Serena also reports that onboarding hasn't been run for this project; I can run it if you like.