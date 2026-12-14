Ticket: filter orders by customer note

Support staff want to find orders by the note the customer left at checkout. Extend the GraphQL
`orders(where: OrderWhereInput)` query with a `customerNote` filter that accepts `StringFilterInput`
(both `eq` and `oneOf`), backed by `Order.customer_note`.

- Follow the existing `where` filter conventions in `saleor/graphql/order/filters.py`
  and the repository's GraphQL rules (descriptions, versioning, schema file).
- Keep `saleor/graphql/schema.graphql` in sync with the change.
- Add tests next to the existing order `where` tests.
- Tests run with pytest against Postgres (`DATABASE_URL` is already set in the environment).
