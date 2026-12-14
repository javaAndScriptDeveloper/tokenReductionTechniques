I added the `customerNote` filter to `orders(where: ...)`, supporting both `eq` and `oneOf`. All 303 tests in `test_order_with_where.py` pass, including 9 new cases that failed before the change, and pre-commit passes. It's committed as `5261217c4` on the detached HEAD you started on, so create a branch if you want to keep it.

**What changed**
- `saleor/graphql/order/filters.py`: new filter on `OrderWhere`, with "Added in Saleor 3.24" in its description.
- `saleor/graphql/schema.graphql`: regenerated.
- `test_order_with_where.py`: covers `eq`, `oneOf`, empty values and `null`.
- `CHANGELOG.md`: added an entry under GraphQL API.

**How it matches**
- Matching is exact and case-sensitive, like `userEmail` and `voucherCode`, so part of a note won't match.
- `eq: ""` returns orders with no note.

**Things to check**
- **Partial matching:** support staff may only remember part of a note. `StringFilterInput` can't do that, so it would need a search feature or a new input type. Confirm with them that exact matching is enough.
- **Performance:** `customer_note` has no index, so on a large orders table this filter may be slow unless other filters narrow it first. I didn't add one because it needs its own concurrent migration; the `filter-benchmark` skill can show whether it's worth it.
- **Draft orders:** `draftOrders` doesn't get the filter, since the ticket only named `orders`.