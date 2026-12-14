Do not change any code. This is an investigation task.

Incident question: a customer was charged but no order was created. To reason about it, trace what
happens when a storefront calls the `checkoutComplete` GraphQL mutation: the mutation class, the
service-layer functions it calls, how the flow differs for checkouts paid with transactions versus the
legacy payment plugins, where the payment is processed, where the order is actually created, and what
happens to the payment if order creation fails.

Answer with a concise written explanation that names the concrete modules, classes and functions involved.
