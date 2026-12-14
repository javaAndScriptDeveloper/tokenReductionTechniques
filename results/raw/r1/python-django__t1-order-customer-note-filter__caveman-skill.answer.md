`orders(where: {customerNote: ...})` now works with `eq` and `oneOf`. Changes uncommitted.

**Changes**
- Filter on `OrderWhere` in `saleor/graphql/order/filters.py`, described as "Added in Saleor 3.24."
- New migration `0229_order_customer_note_idx.py` builds index concurrently; model updated. `saleor/graphql/CLAUDE.md` requires index for new filters.
- `schema.graphql` regenerated, CHANGELOG line added, 9 test cases added.

**Verification**
- New tests failed before the filter, pass after (9/9).
- Whole `test_order_with_where.py`: 303 passed.
- `pre-commit` on changed files passed, including mypy, schema check and missing-migration check.

**Behaviour to tell support**
- Match is exact and case-sensitive: "Leave at" does not find "Leave at the door". Ticket asked only `eq`/`oneOf`. If staff need partial-text search, that is a separate change (different input type and trigram index).
- `eq: ""` returns orders with no note. `eq: null`, `{}` and `oneOf: []` return nothing.

**Judgement calls**
- Hash index, not B-tree: B-tree would reject very long notes, so saving such an order would fail. Not checked with `EXPLAIN` on large data.
- Only `orders` query. `draftOrders` and customer order lists unchanged.
- Version 3.24 taken from `pyproject.toml` and CHANGELOG; latest git tag here is only `3.21.0-a.0`.
- `saleor/graphql/CLAUDE.md` names schema command `graphql_schema`; real one is `get_graphql_schema`. Worth fixing there.