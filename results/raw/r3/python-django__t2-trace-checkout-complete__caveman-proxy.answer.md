I read the mutation and `saleor/checkout/complete_checkout.py` and changed nothing. I did not read the body of `_create_order` or `_create_order_from_checkout`, so what happens inside order creation is inferred from how the callers handle it. Line numbers are in `complete_checkout.py` unless a file is named.

## Call path

1. `CheckoutComplete.perform_mutation` in `graphql/checkout/mutations/checkout_complete.py:242` does the GraphQL-level work:
   - It resolves the checkout with `get_checkout`.
   - If the checkout is already gone, it returns the existing order found via `Order.objects.get_by_checkout_token`. This makes the mutation idempotent.
   - It validates the email, fetches lines with `fetch_checkout_lines` and builds `fetch_checkout_info`.
   - It runs `validate_checkout_addresses`, then calls `complete_checkout(...)` and wraps the result as `(order, confirmation_needed, confirmation_data)`.
2. `complete_checkout` (`:1729`) recalculates taxes with `fetch_checkout_data`, then picks a flow.
   - **Transaction flow:** it is used if the checkout is fully authorized (`authorize_status == FULL`), or has `payment_transactions` and no active legacy `Payment`, or the channel has `allow_unpaid_orders`, or the checkout total is zero under `TRANSACTION_FLOW`. It calls `complete_checkout_with_transaction`.
   - **Legacy payment flow:** anything else calls `complete_checkout_with_payment`.

## Transaction flow (`complete_checkout_with_transaction`, `:1805`)

- No payment is processed here. The money was already authorized or charged earlier through `TransactionItem`s, using transaction webhooks or an app.
- It runs `_prepare_checkout_with_transactions`, then `create_order_from_checkout` (`:1591`).
- `create_order_from_checkout` locks the checkout with `select_for_update` inside `transaction.atomic()` and calls `_create_order_from_checkout`, which builds the order and lines, allocates stock and deletes the checkout. A voucher usage increment runs in its own earlier atomic block.
- On `InsufficientStock` or `GiftCardNotApplicable` it calls `_complete_checkout_fail_handler`, then re-raises. `complete_checkout_with_transaction` turns these into `ValidationError`s.
- I could not see whether that handler call passes a payment. There is no legacy `Payment` in this flow, so nothing is refunded or voided. The customer's authorized or charged transaction stays untouched, and any reversal is up to the app or the merchant.

## Legacy payment flow (`complete_checkout_with_payment`, `:1864`)

It runs in three separate DB transactions, each using `transaction_with_commit_on_errors`.

1. **Pre-payment (`:1883`).**
   - It locks the checkout and sets `completing_started_at`.
   - It calls `complete_checkout_pre_payment_part`, which validates the checkout and builds `order_data` through `_get_order_data`.
   - It reserves stock with `_reserve_stocks_without_availability_check`.
2. **Payment (`:1921`).**
   - This is where the customer is charged. `_process_payment` (`:1068`) calls `gateway.confirm` if `payment.to_confirm`, otherwise `gateway.process_payment`. Both are in `payment/gateway.py` and call the payment plugin.
   - A failure or `PaymentError` calls `_complete_checkout_fail_handler` and raises a `ValidationError`.
   - If the payment became inactive meanwhile, the fail handler refunds or voids it.
   - This block is deliberately outside the stock-locking transaction.
3. **Post-payment (`:1961`).**
   - It re-locks the checkout and calls `complete_checkout_post_payment_part` (`:1158`).
   - If the gateway returned `action_required` (such as 3DS), no order is created and the voucher usage is released. The client must call `checkoutComplete` again.
   - Otherwise, unless `_is_refund_ongoing`, it calls `_create_order` (`:777`) and then `delete_checkouts`. **This is where the order is actually created in this flow.**

## What happens to the payment if order creation fails

`complete_checkout_post_payment_part` catches only two exceptions around `_create_order`:

- `InsufficientStock`
- `GiftCardNotApplicable`

Both call `_complete_checkout_fail_handler` with the payment. That releases `completing_started_at`, releases voucher usage and calls `gateway.payment_refund_or_void`. It refunds if `can_refund()` and voids if `can_void()`, and skips a refund that is already ongoing. After that it raises a `ValidationError`.

**Any other exception is not handled.** Examples are `TaxError`, a DB `OperationalError` or deadlock, a plugin or webhook exception, or the pod being killed or timing out between the charge and the order commit.
- No refund or void runs.
- The charge stands, and `transaction_with_commit_on_errors` only commits whatever succeeded.
- The checkout survives with `completing_started_at` still set.
- This is the most likely cause of "charged, no order".

The refund itself can also fail. `payment_refund_or_void` calls `refund` or `void`, which go through the gateway and can raise `PaymentError`. That would leave the charge in place and replace the original error.

## Where to look for the incident

- Find the `Payment` with a successful `CAPTURE` or `AUTH` `Transaction` and no `REFUND_ONGOING` or `VOID` transaction. Check whether its `checkout_id` still exists and whether `completing_started_at` is set.
- If the checkout is gone but no order has that `checkout_token`, check whether `delete_checkouts` ran in a transaction that later rolled back.
- Search logs for exceptions raised inside `complete_checkout_post_payment_part` or `_create_order` that are not `InsufficientStock` or `GiftCardNotApplicable`.
- For transaction-flow checkouts, check `TransactionItem` status (`authorize_status`, `charge_status`) and whether the checkout was fully authorized when `create_order_from_checkout` failed.