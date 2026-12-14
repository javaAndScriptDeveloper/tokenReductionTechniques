# `checkoutComplete` trace, and where a charge can end up with no order

I read the code but did not run anything or change any files. A few spans of `create_order_from_checkout` were elided in my view, so I flag those below. All paths are under `saleor/`.

## 1. Entry point

`graphql/checkout/mutations/checkout_complete.py`, `CheckoutComplete.perform_mutation`:
- It loads the checkout with `get_checkout`.
- If the checkout is gone, it looks up `Order.objects.get_by_checkout_token` and returns that order as a success. This is the idempotent retry path.
- It then runs `validate_checkout_email`, `fetch_checkout_lines` and `fetch_checkout_info`, followed by `validate_checkout_addresses`.
- It resolves the customer, with impersonation support.
- It calls the service function `checkout/complete_checkout.py::complete_checkout(...)`. That returns `(order, action_required, action_data)`, and the mutation wraps them in `CheckoutComplete(order=..., confirmation_needed=..., confirmation_data=...)`.

The mutation does no payment or order work itself.

## 2. Branching: transactions or legacy payment

`complete_checkout()` recalculates taxes with `fetch_checkout_data`. It then takes the transaction path if any of these hold:
- `checkout.authorize_status == FULL`
- the checkout has `payment_transactions` and no `get_last_active_payment()`
- `channel.allow_unpaid_orders` is set
- the checkout total is zero and the channel's `order_mark_as_paid_strategy` is `TRANSACTION_FLOW`

Otherwise it takes the legacy `Payment` path.

### Transaction flow: `complete_checkout_with_transaction`
- **Payment:** the money is already authorized or charged outside this mutation, through `TransactionItem` and `transactionProcess`/`transactionInitialize` and the payment app. `checkoutComplete` does not move money here.
- **Validation:** `_prepare_checkout_with_transactions` checks `authorize_status`, the voucher and the gift cards. It then runs `_prepare_checkout` and `manager.preprocess_order_creation`.
- **Order creation:** `create_order_from_checkout(delete_checkout=True)`. This opens a `transaction.atomic()` block with `select_for_update` on the checkout. Inside it, `_create_order_from_checkout` builds the order and the checkout is deleted with `delete_checkouts`.
- **On failure:** `_complete_checkout_fail_handler` is called without a payment, so it only releases the voucher usage and the `completing_started_at` flag. Nothing is refunded, which is correct here because the app owns the funds.

### Legacy flow: `complete_checkout_with_payment`
It runs in three separate `transaction_with_commit_on_errors()` blocks:
1. **Pre-payment:** lock the checkout and set `completing_started_at`. `complete_checkout_pre_payment_part` runs `_prepare_checkout_with_payment` (which calls `clean_checkout_payment`) and `_get_order_data`. Then `_reserve_stocks_without_availability_check` runs.
2. **Payment:** this is where the money moves. `_process_payment` calls `gateway.confirm` if `payment.to_confirm`, otherwise `gateway.process_payment`. The external gateway call happens inside a DB transaction, with the checkout and the `Payment` row locked. If the payment was deactivated in the meantime, it calls the fail handler and raises `INACTIVE_PAYMENT`.
3. **Post-payment:** `complete_checkout_post_payment_part` calls `_create_order`, then `delete_checkouts`. This is where the order is created.

## 3. What happens to the payment if order creation fails

`_complete_checkout_fail_handler(..., payment=payment)` calls `gateway.payment_refund_or_void`. It is only wired to specific failures:

| Failure | Refund or void? |
|---|---|
| `_process_payment` raises `PaymentError` | Not needed, because the charge failed |
| `_prepare_checkout_with_payment` or `_get_order_data` raises `ValidationError` | Yes, but this is before payment |
| Payment found inactive after processing | Yes |
| `_create_order` raises `InsufficientStock` | Yes |
| `_create_order` raises `GiftCardNotApplicable` | Yes |
| Any other exception in `_create_order` | **No** |
| Any `DatabaseError` in the post-payment block | **No** |

## 4. Ways to get "charged but no order", in the legacy flow

These come from reading the code. I have not reproduced any of them.

1. **Unhandled exception in the post-payment block.** Only `InsufficientStock` and `GiftCardNotApplicable` are caught in `complete_checkout_post_payment_part`. Anything else from `_create_order` propagates with no refund or void. Examples are a tax or plugin error, a data error, or a bug in line or discount creation. The gateway has already captured the money.
2. **`DatabaseError` in block 3.** `transaction_with_commit_on_errors` re-raises `DatabaseError` immediately, so the whole block rolls back. Block 2, with the charge recorded, was already committed. The result is a captured payment, no order, and a checkout that still exists with `completing_started_at` set. Nothing triggers a refund.
3. **Failure after the gateway call but before block 2 commits.** The gateway call runs inside the open transaction. A `DatabaseError` from `payment.refresh_from_db()` (or any other DB error in that block) rolls back the local `Payment` and `Transaction` rows while the gateway still holds the charge.
4. **Process death between blocks.** If the pod is killed or times out after block 2 commits and before block 3, the payment is captured and the checkout survives. It is stuck with `completing_started_at` set, and nothing here refunds it.
5. **`action_required` (3DS and similar).** The mutation returns `order=None` with `confirmation_needed=True`. This is expected and not a bug. If the storefront never calls `checkoutComplete` again to confirm, the customer can end up with an authorized or charged payment and no order.
6. **`_is_refund_ongoing(payment)`.** If a refund is already in progress, the order step is skipped silently and `order=None` is returned, with no error.

The transaction flow has no equivalent of items 1 to 4. The charge is not made in this mutation, so a failed order creation rolls back cleanly. The remaining risk is that the payment app's authorization is never released, and that is outside `checkoutComplete`.

## 5. What I didn't see

- Part of the `except` handling in `create_order_from_checkout`, including the `TaxDataError` path. I couldn't confirm whether it calls the fail handler.
- The body of `_create_order` and `_create_order_from_checkout`. I know where they sit in the flow but didn't read their internals.
- `gateway.payment_refund_or_void` itself, so I can't say how it behaves if the refund call fails.

## 6. Checks for the incident

For the affected checkout token:
- Look for a surviving `Checkout` row with `completing_started_at` set, which points to items 2 to 4.
- Look for a `Payment` that is captured, with `Transaction` rows, and no matching `Order` from `get_by_checkout_token`.
- Search the logs around that time for exceptions in `complete_checkout_post_payment_part` or `_create_order`.