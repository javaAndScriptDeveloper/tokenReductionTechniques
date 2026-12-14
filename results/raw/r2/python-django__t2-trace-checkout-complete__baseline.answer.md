A customer can be charged with no order. Saleor only refunds on a few specific failures, and several other exits leave the money where it is. This comes from reading the code; I ran nothing and changed no files. Paths are relative to `saleor/`.

## Entry point

`CheckoutComplete.perform_mutation` (`graphql/checkout/mutations/checkout_complete.py`):

1. Loads the checkout. If it's gone but `Order.objects.get_by_checkout_token` finds an order, it returns that order, so retries are safe.
2. Checks the email, line availability, that lines exist, and shipping and billing addresses (`validate_checkout_addresses`).
3. Calls `complete_checkout()` (`checkout/complete_checkout.py:1729`).

`complete_checkout` recalculates prices (`fetch_checkout_data`), rejects on `tax_error`, then picks a flow. It uses the **transaction flow** if any of these is true, and the **legacy payment flow** otherwise:

- `authorize_status == FULL`
- there are `TransactionItem`s and no active `Payment`
- the channel has `allow_unpaid_orders`
- the total is zero and the channel uses `TRANSACTION_FLOW`

## Transaction flow (`TransactionItem`)

**Saleor takes no payment here.** A payment app has already moved the money, and `checkoutComplete` only turns the checkout into an order:

`complete_checkout_with_transaction` → `_prepare_checkout_with_transactions` → `create_order_from_checkout` → `_create_order_from_checkout`

- **Order creation:** `Order.objects.create` runs under a `select_for_update` lock on the checkout. Lines, stock allocation and gift cards follow, payments and transactions are re-pointed to the order, and the checkout is deleted.
- **On failure:** the order rolls back and **nothing is refunded or voided**. This covers not fully authorized (unless unpaid orders are allowed), stock, voucher, gift card, tax and address errors. The checkout and its transactions remain.

A legacy `Payment` can also reach this flow, for example with `allow_unpaid_orders`. It gets attached to the order without being processed.

## Legacy plugin flow (`Payment`)

`complete_checkout_with_payment` (line 1864) runs three separate transactions:

| Phase | What happens | On failure |
|---|---|---|
| 1. `complete_checkout_pre_payment_part` | Checks that payments cover the total, builds order data (`_get_order_data`), then reserves stock | `ValidationError` → `_complete_checkout_fail_handler` → **refund or void** |
| 2. `_process_payment` | **Payment is processed:** `gateway.confirm` or `gateway.process_payment` → plugin manager | `PaymentError` → releases voucher, **no refund**. Payment turned inactive meanwhile → refund or void |
| 3. `complete_checkout_post_payment_part` → `_create_order` (line 777) | **Order is created**, then the checkout is deleted | Only `InsufficientStock` and `GiftCardNotApplicable` → **refund or void** |

If the gateway asks for another step (such as 3-D Secure), the response has `confirmationNeeded=true` and no order is created until the storefront calls again.

The refund is `gateway.payment_refund_or_void` (`payment/gateway.py:546`). It's a single synchronous call with no retry here. If it fails, its `PaymentError` replaces the original error.

## Likely causes of "charged, no order"

**Legacy plugins**
1. **The second call never happens** after 3-D Secure or a redirect.
2. **A retry fails an early check.** Mutation-level validation or the tax check raises before any refund logic, even if the money was already taken.
3. **Phase 3 fails with any other exception**, such as a database error or a bug. The order rolls back, phase 2 stays committed, and there's no refund.
4. **The process dies or the database fails during phase 2**, after the provider charged. Saleor's `Transaction` row is rolled back, so it may have no record of the charge.
5. **A gateway error hides a real charge.** It's recorded as a failure and not refunded.
6. **A refund is marked ongoing** (`_is_refund_ongoing`). The response has no order and no error.

**Transaction apps**

7. **`checkoutComplete` is never called, or it fails**, for instance because the total changed after payment (`CHECKOUT_NOT_FULLY_PAID`).

## Safety nets (all conditional)

- **Automatic completion** (`checkout/tasks.py`): only on channels with `automatically_complete_fully_paid_checkouts`, for fully authorized checkouts.
- **Fund release** (`transaction_release_funds_for_checkout_task`): only for `TransactionItem`s, on channels with `release_funds_for_expired_checkouts`, after a waiting period.
- **Stripe webhooks** (`_finalize_checkout`): retries completion, but only logs a `ValidationError` at info level.
- **Cleanup risk:** `delete_expired_checkouts` spares checkouts with funded `TransactionItem`s, but not ones with only a legacy `Payment`.

## What to check for this incident

- **Which flow:** does the payment exist as a `TransactionItem` or a `Payment`?
- **Legacy:** look at `Payment.charge_status`, `to_confirm`, `is_active` and its `Transaction` rows, and compare them with the provider's records.
- **Checkout:** does it still exist? A leftover `completing_started_at` suggests completion was interrupted or hit an unhandled error.
- **Logs:** search for the `checkoutComplete` errors, "Failed to complete checkout" and "Automatic checkout completion failed".