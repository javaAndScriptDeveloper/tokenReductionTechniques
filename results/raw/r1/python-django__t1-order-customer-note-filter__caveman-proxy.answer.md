`orders(where: {customerNote: ...})` now works with `eq` and `oneOf`. The 6 focused tests pass: the 3 new ones and the existing `userEmail` ones I ran alongside. `makemigrations --check` is clean. I didn't run the rest of the test suite, and I didn't commit anything.

- **Filter:** `saleor/graphql/order/filters.py` has a new `filter_where_customer_note`, which reuses `filter_where_by_value_field` like `userEmail`. The field is on `OrderWhere` only, so draft orders don't get it. I tagged it `ADDED_IN_324` because `main` already uses 3.24.
- **Schema:** I regenerated `saleor/graphql/schema.graphql`. The command in the repo guidance, `graphql_schema`, doesn't exist here. I used `get_graphql_schema` and redirected its output to the file.
- **Index:** `saleor/graphql/CLAUDE.md` requires a concurrent index for each filtered field. I added one in `0229_order_customer_note_idx.py`, in its own non-atomic migration. It's a hash index, not the BTree used elsewhere in the model. `customer_note` is an unbounded `TextField`, and a BTree index would reject inserts of notes over about 2.7 KB. A hash index covers equality and `IN` with no size limit.
- **Tests:** The tests are in `test_order_with_where.py`, next to the `userEmail` ones. They cover `eq`, `oneOf` and `eq: null`.

On a large `order_order` table, the concurrent hash index build takes a while. I didn't benchmark the query plan.