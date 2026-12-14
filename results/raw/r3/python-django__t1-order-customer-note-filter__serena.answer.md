`orders(where: {customerNote: ...})` now works with both `eq` and `oneOf`. All 1045 order query tests pass, and ruff and mypy are clean on the changed code. Nothing is committed yet.

**Changes**
- **Filter:** added `customerNote` to `OrderWhere` in `saleor/graphql/order/filters.py`, described and marked "Added in Saleor 3.24".
- **Schema:** regenerated `schema.graphql`; the only difference is the new field.
- **Tests:** added 9 cases to `test_order_with_where.py`, covering `eq`, `oneOf`, no match, and empty or null input. They failed before the filter existed and pass now.
- **Changelog:** added a line under "GraphQL API".

**How it behaves**
- **Exact match only:** matching is case-sensitive and needs the whole note, so `"Leave at"` won't find "Leave at the door". Support staff may expect partial matching. `StringFilterInput` doesn't offer that, but the existing `search` argument already covers customer notes.
- **Empty string:** `eq: ""` returns orders with no note.
- **Scope:** only the `orders` query has the filter, not draft orders or a customer's own order list.

**Decision for you: indexing**
`customer_note` has no index, so on a large orders table this filter may be slow, especially without other filters. I didn't add one because the ticket didn't ask for a migration. If you want it, I'd use a hash index built concurrently. It suits exact matching, and a normal B-tree index could reject writes of very long notes.