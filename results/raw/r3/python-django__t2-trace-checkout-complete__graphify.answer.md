A customer can be charged with no order in both flows. With transactions, a failed completion never refunds immediately. With legacy payment plugins, only certain failures trigger a refund. This comes from reading the code; I ran no tests and had no incident data.

## Call path
`CheckoutComplete.perform_mutation` (`saleor/graphql/checkout/mutations/checkout_complete.py:242`):

1. If the checkout is gone, it returns the existing order found by `Order.objects.get_by_checkout_token`.
2. It checks email, lines and variant availability, then runs `validate_checkout_addresses`, which includes shipping.
3. It calls `complete_checkout` (`saleor/checkout/complete_checkout.py:1729`), which refreshes prices and taxes through `fetch_checkout_data` and picks a flow.

The **transaction flow** is used if any of these hold (otherwise the legacy payment flow is used):
- `authorize_status == FULL`
- the checkout has transactions and no active `Payment`
- the channel has `allow_unpaid_orders`
- the total is zero and the channel uses `TRANSACTION_FLOW`

## Transaction flow
**Payment happens before this mutation**, through `transactionInitialize`, `transactionProcess` or the payment app's `transactionEventReport`.

`complete_checkout_with_transaction`:
- `_prepare_checkout_with_transactions` checks billing address, full authorization (unless unpaid orders are allowed), voucher, gift cards, shipping and channel.
- `create_order_from_checkout` locks the checkout row.
- `_create_order_from_checkout` does **`Order.objects.create`**, creates lines and allocations, moves payments and transactions to the order, and then the checkout is deleted.

**On failure:** the order is rolled back and the `TransactionItem` stays on the checkout. `_complete_checkout_fail_handler` gets no payment, so nothing is refunded. A `TaxDataError` raised after order creation also rolls it back.

Recovery depends on channel settings:
- **Retry:** `automatic_checkout_completion_task`, if `automatically_complete_fully_paid_checkouts` is on. It only logs `ValidationError` as a warning.
- **Release funds:** `transaction_release_funds_for_checkout_task`, if `release_funds_for_expired_checkouts` is on, after the TTL and only for `automatically_refundable` checkouts.

## Legacy payment flow
`complete_checkout_with_payment` runs in three separate database transactions:

| Phase | What happens |
|---|---|
| 1 | Lock the checkout, set `completing_started_at`, run `complete_checkout_pre_payment_part` (validation and `_get_order_data`), reserve stock |
| 2 | **Charge:** `_process_payment` calls `gateway.process_payment` or `gateway.confirm`; this commits on its own |
| 3 | `complete_checkout_post_payment_part` calls **`_create_order`**, then `delete_checkouts` |

`_complete_checkout_fail_handler` calls `gateway.payment_refund_or_void` when:
- phase 1 raises `ValidationError`
- the payment became inactive during phase 2
- phase 3 raises `InsufficientStock` or `GiftCardNotApplicable`

## Ways to end up charged with no order (legacy flow unless noted)
1. **The process dies between phase 2 and phase 3** (pod killed, timeout). The charge is committed and nothing in this path compensates.
2. **Phase 3 raises any other exception.** There is no refund. A `DatabaseError` also rolls back phase 3, while the charge stays committed.
3. **The gateway charges but the response is lost or invalid.** `_fetch_gateway_response` records a failure, and `_process_payment` calls the fail handler without the payment.
4. **The refund itself fails.** `gateway.refund` raises `PaymentError`, and the money stays captured.
5. **An early check fails (both flows).** Email, variants, lines, addresses, shipping and the tax check all run before any fail handler, so money already taken is not refunded there.
6. **3-D Secure or another extra step.** The result is `confirmationNeeded=True` and no order until the storefront calls again. If it never does, check at the gateway whether funds were captured.
7. **A refund is already ongoing.** `_is_refund_ongoing` skips order creation without an error.
8. **Routing mismatch.** On an `allow_unpaid_orders` channel, a legacy `Payment` goes down the transaction flow, which never processes or confirms it.

## What to check for this incident
- **Order:** search `Order.checkout_token` first, since it may exist after all.
- **Checkout:** does it still exist, and what are its `completing_started_at` and `last_automatic_completion_attempt`? A leftover `completing_started_at` suggests phase 2 or 3 was interrupted.
- **Money records:** is there a `TransactionItem`, or a `Payment` with its `Transaction` rows (capture, refund, void)?
- **Channel:** check `allow_unpaid_orders`, automatic completion and fund-release settings.
- **Logs and gateway:** look for "Error encountered while executing payment gateway", "Gateway response validation failed" or "Tax app error", and compare with the gateway's own record.