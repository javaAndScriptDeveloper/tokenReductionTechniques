## What I traced

I read the code only and changed nothing. I didn't read `_create_order_from_checkout` (line 1401) or the middle of `create_order_from_checkout` (about lines 1597–1715). The transaction-flow details below are partly inferred from `complete_checkout_with_transaction` and from the handlers I could see. Check those two functions before you rely on that part.

## Entry point

- `CheckoutComplete.perform_mutation` is in `saleor/graphql/checkout/mutations/checkout_complete.py:242`.
- It loads the checkout and runs these checks:
  - metadata permissions
  - `validate_checkout_email`
  - available variants and non-empty lines
  - `fetch_checkout_info`
  - `validate_checkout_addresses`
- If the checkout is already gone, it looks up `Order.objects.get_by_checkout_token` and returns that order as a success. This is the idempotent "already completed" path.
- Otherwise it calls `complete_checkout(...)` and returns `(order, action_required, action_data)`.
- The mutation does no payment or order logic. It only validates and orchestrates.

## Routing: `complete_checkout` (`saleor/checkout/complete_checkout.py:1729`)

It refreshes prices with `fetch_checkout_data` and rejects the request if there is a tax error. It then takes the transaction path if any of these hold:
- `authorize_status == FULL`
- the checkout has `payment_transactions` and no active legacy `Payment`
- `channel.allow_unpaid_orders` is set
- the checkout total is zero and the channel's `order_mark_as_paid_strategy` is `TRANSACTION_FLOW`

Otherwise it takes the legacy `Payment` path.

## Transaction flow (Transactions API apps)

- **Function:** `complete_checkout_with_transaction` (line 1805).
- **Where payment is processed:** not in this call. The app authorized or charged earlier through `transactionInitialize` and `transactionProcess`, and Saleor only reads `checkout.authorize_status`.
- **Checks:** `_prepare_checkout_with_transactions` checks that the authorized amount covers the total, the voucher and gift cards, the billing address, and `manager.preprocess_order_creation`.
- **Order creation:** `create_order_from_checkout(..., delete_checkout=True)` (line 1591) does this. It uses `transaction.atomic()` blocks and a `select_for_update` on the checkout, and it deletes the checkout.
- **If order creation fails:** nothing is refunded by this code. The money is held or charged at the PSP through the transaction item.
  - The `_complete_checkout_fail_handler` calls I saw in `create_order_from_checkout` for `InsufficientStock` and `GiftCardNotApplicable` are called without a `payment=`, so they only release the voucher and reset `completing_started_at`.
  - `complete_checkout_with_transaction` then re-raises these as `ValidationError`.
  - The customer stays charged with no order until the checkout is retried or the app refunds. Any other exception propagates.

## Legacy payment flow

- **Function:** `complete_checkout_with_payment` (line 1864). It runs three separate `transaction_with_commit_on_errors()` blocks.

1. **Pre-payment**
   - It locks the checkout with `select_for_update` and sets `completing_started_at`.
   - `complete_checkout_pre_payment_part` calls `_prepare_checkout_with_payment` and `_get_order_data` to build `order_data`.
   - `_reserve_stocks_without_availability_check` adds a temporary reservation.
   - On `ValidationError` it calls `_complete_checkout_fail_handler(..., payment=payment)`.

2. **Payment**
   - It locks the checkout and the `Payment`, then calls `_process_payment` (line 1068).
   - `_process_payment` calls `gateway.confirm` when `payment.to_confirm` is set. Otherwise it calls `gateway.process_payment`, which runs the plugin and charges or authorizes the customer.
   - If the transaction is not successful, it calls `_complete_checkout_fail_handler` and raises a `PAYMENT_ERROR` `ValidationError`.
   - If the payment became inactive during processing, it runs the fail handler with the payment and raises `INACTIVE_PAYMENT`.
   - The payment is processed outside the stock-locking transaction, so other buyers aren't blocked. This is also the point where the customer is charged.

3. **Post-payment**
   - It locks the checkout again and runs `complete_checkout_post_payment_part` (line 1158).
   - That function stores the customer id.
   - If `action_required` is set (for example 3DS), it releases the voucher and returns `confirmation_needed`, with no order.
   - Otherwise, unless `_is_refund_ongoing(payment)`, it calls `_create_order` and then `delete_checkouts`.
   - `_create_order` is `@traced_atomic_transaction` and is idempotent. It returns an existing order for the same `checkout_token`.
   - If the checkout row is gone at any step, the code returns the existing order found by token.

## What happens to the payment when order creation fails (legacy)

Only two exceptions are handled. In `complete_checkout_post_payment_part`, `InsufficientStock` and `GiftCardNotApplicable` call `_complete_checkout_fail_handler(..., payment=payment)`. That function:
- clears `completing_started_at`
- releases voucher usage
- calls `gateway.payment_refund_or_void` (`saleor/payment/gateway.py:546`), which refunds if `can_refund()` and voids if `can_void()`

## Where a charged customer can end up with no order

The charge happens in step 2, and the order is created in a separate step 3. The two are not atomic, so these gaps exist:

- **Other exceptions in step 3.**
  - Examples are a `DatabaseError`, a `TaxError`, or a bug inside `_create_order` or `_post_create_order_actions`.
  - They propagate without the fail handler, so there is no refund or void.
  - `transaction_with_commit_on_errors` re-raises non-DB exceptions after the commit, which keeps the reservation and the `completing_started_at` state.
  - On a `DatabaseError` the transaction rolls back and the exception is raised.
  - The `Payment` stays charged.
- **Crash or kill between steps 2 and 3.** A pod kill, timeout, or deploy leaves the charge captured, no order, and the checkout still present with `completing_started_at` set.
- **The refund or void can itself fail.** `payment_refund_or_void` runs inside the fail handler. If the gateway errors there, the customer stays charged.
- **Transaction flow.** There is no automatic refund path. Recovery depends on the app, or on the storefront or Saleor retrying `checkoutComplete`. The idempotent order lookup by `checkout_token` makes a retry safe.

## Where to look in the incident

1. Check whether the checkout still exists and whether `completing_started_at` is set. If both are true, completion died partway.
2. Look at the order's `checkout_token` and the payment's `TransactionKind` rows. Look for a missing `REFUND` or `VOID` after a successful capture.
3. Search logs and Sentry for exceptions in `complete_checkout_post_payment_part` or `_create_order`.
4. For Transactions API checkouts, check the `TransactionItem` and its events. Find out whether the storefront retried `checkoutComplete`.