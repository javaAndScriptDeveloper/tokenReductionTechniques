The ticket was already implemented on this branch in commit `f660fa5e6` ("Add customerNote filter to orders where input"), so I checked it and changed nothing.

**What's in the commit**
- **Filter:** `customerNote: StringFilterInput` on `OrderWhereInput`, supporting `eq` and `oneOf` against `Order.customer_note`, following the same pattern as `voucherCode`.
- **Schema and docs:** the field description carries "Added in Saleor 3.24" (the project is at `3.24.0-a.0`), `schema.graphql` is updated and there's a CHANGELOG entry.
- **Tests:** parametrized cases in `test_order_with_where.py` cover `eq`, `oneOf`, exact-match behaviour, empty strings and lists, and null inputs.
- **Index (beyond the ticket):** a hash index on `customer_note`, built concurrently in migration `0229_order_customer_note_idx`. A B-tree index would reject very long notes on write.

**Checks run now**
- `test_order_with_where.py`: 302 passed.
- The generated GraphQL schema is identical to the committed `schema.graphql`.
- `makemigrations --check order`: no changes detected.

I didn't run ruff or mypy, and I didn't check with `EXPLAIN` that queries actually use the new index.

**Behaviour to tell support staff:** matching is exact and case-sensitive, so searching for part of a note returns nothing. That fits the `eq`/`oneOf` requirement in the ticket. If they need to search for words within a note, that would be a separate change, either to the order `search` or as a new filter type.