I've finished tracing it, from reading the code only; I ran and changed nothing. The short version is that **a failed order creation only sometimes gives the money back**, and which cases do depends on the payment flow.

## Entry point
`CheckoutComplete.perform_mutation` (`saleor/graphql/checkout/mutations/checkout_complete.py`):
1. Loads the checkout. If it's already gone, it returns the existing order found by `Order.objects.get_by_checkout_token`.
2. Validates email, lines, variant availability, addresses and shipping.
3. Calls `complete_checkout` in `saleor/checkout/complete_checkout.py`.

`complete_checkout` recalculates prices and taxes, then takes the **transaction flow** if any of these hold, and the **legacy payment flow** otherwise:
- the checkout is fully authorized
- it has `TransactionItem`s and no active `Payment`
- the channel has `allow_unpaid_orders`
- the total is zero and the channel uses `TRANSACTION_FLOW`

## Transaction flow
**Payment:** it happens *before* this mutation, through a payment app (`transactionInitialize`, `transactionProcess`, `transactionEventReport`). `checkoutComplete` charges nothing.

**Order creation:** `complete_checkout_with_transaction` → `_prepare_checkout_with_transactions` → `create_order_from_checkout` → `_create_order_from_checkout`. This locks the checkout, creates the order and lines, allocates stock, moves the transactions to the order and deletes the checkout. Events and email are sent on commit.

**On failure:** nothing is refunded or voided here. The order writes roll back, and the money stays on the checkout's `TransactionItem`.

## Legacy payment flow
`complete_checkout_with_payment` runs three separate DB transactions:

| Phase | What happens |
|---|---|
| 1 | Lock the checkout. `complete_checkout_pre_payment_part` validates and builds `order_data`, then stock is reserved. |
| 2 | `_process_payment` calls `gateway.process_payment`, or `gateway.confirm` for 3DS, which calls the plugin. **This is where the charge happens.** |
| 3 | Re-lock the checkout. `complete_checkout_post_payment_part` → `_create_order`, then `delete_checkouts`. |

`_complete_checkout_fail_handler` calls `gateway.payment_refund_or_void`. It runs on validation failures in phase 1, a failed payment in phase 2, a payment that became inactive, and `InsufficientStock` or `GiftCardNotApplicable` in phase 3.

## Ways to end up charged with no order

**Legacy flow**
- **Other errors in phase 3 get no refund.** Only those two exceptions are caught. `PreorderAllocationError`, database errors and bugs skip the refund, while the phase 2 charge is already committed.
- **The process dies during phase 2.** The provider may have charged, but the `Transaction` row rolls back, so Saleor may have no record of it.
- **The process dies between phases 2 and 3.** The charge is recorded, but there is no order.
- **The refund itself fails.** It raises `PaymentError`, which replaces the original error, and I found no retry in this path.
- **The checkout disappears before phase 3** and no order has its token. The mutation returns `order: null` with no refund.
- **A refund is already ongoing.** `_is_refund_ongoing` skips order creation without raising an error.
- **3DS is never finished.** `confirmationNeeded: true` means no order until a second call. For Stripe, `payment/gateways/stripe/webhooks.py::_finalize_checkout` can complete it instead. It only logs a `ValidationError` from `complete_checkout`.

**Transaction flow**
- **The client never calls `checkoutComplete`, or it fails.** Causes include not fully authorized, voucher, gift card, stock, tax app error (`TaxDataError`) or an inactive channel.

## Recovery for the transaction flow (both off by default)
- **Automatic completion:** `trigger_automatic_checkout_completion_task` retries fully authorized checkouts if the channel has `automatically_complete_fully_paid_checkouts`.
- **Fund release:** `transaction_release_funds_for_checkout_task` (`payment/tasks.py`) requests a refund or cancel if the channel has `release_funds_for_expired_checkouts`. It waits for the TTL (6 hours by default) and requires `automatically_refundable`.

## What to check for this incident
1. Search for an order with `checkout_token` equal to the checkout's ID, in case one does exist.
2. See whether the money is on a `Payment` or a `TransactionItem`.
3. **For a `Payment`:** check its `Transaction` rows for a successful capture with or without a refund, and look in the logs around that time. If there are no rows but the provider shows a charge, suspect a phase 2 crash.
4. **For a `TransactionItem`:** check `checkout.authorize_status`, the two channel settings above, and whether the client's `checkoutComplete` call returned errors. "Automatic checkout completion failed" in the logs is also relevant.

One side issue, unrelated to the charge: in `create_order_from_checkout`, the fail handler's voucher release runs inside the transaction that the re-raised exception rolls back. A voucher's usage may therefore stay counted after a failed completion. I haven't confirmed this with a test.