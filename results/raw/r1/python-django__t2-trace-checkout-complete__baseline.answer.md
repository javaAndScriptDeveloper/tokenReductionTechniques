**A charge with no order is possible in both payment flows.** Which one applies to your customer decides where to look. This comes from reading the code; I ran nothing and changed nothing.

## Entry point
`CheckoutComplete.perform_mutation` (`saleor/graphql/checkout/mutations/checkout_complete.py:242`):

1. It loads the checkout. If the checkout is gone but an order has its token (`Order.objects.get_by_checkout_token`), it returns that order as a success.
2. It validates the email, lines, variant availability, addresses and shipping.
3. It calls `complete_checkout()` in `saleor/checkout/complete_checkout.py:1729`.

`complete_checkout` recalculates prices and taxes (`fetch_checkout_data`), then picks a flow (line 1771). It uses the **transaction flow** if any of these hold:
- the checkout is fully authorized;
- it has `TransactionItem`s and no active `Payment`;
- the channel allows unpaid orders;
- the total is zero and the channel uses `TRANSACTION_FLOW`.

Otherwise it uses the **legacy payment flow**. A legacy `Payment` on an "allow unpaid orders" channel therefore takes the transaction flow and is never processed here.

## Transaction flow
`complete_checkout_with_transaction` → `_prepare_checkout_with_transactions` → `create_order_from_checkout` → `_create_order_from_checkout`.

- **No money moves in the mutation.** The charge happened earlier, through the transaction mutations or the payment app.
- **Checks:** billing address, authorization coverage, voucher, gift cards, shipping, channel, redirect URL and `preprocess_order_creation` (taxes).
- **Order creation:** under `select_for_update` on the checkout, `Order.objects.create` (line 1483) is followed by lines, stock and preorder allocation, gift cards, and moving payments and transactions to the order. The checkout is then deleted. Events and email go out `on_commit`.
- **On failure:** the database work rolls back and **nothing refunds or voids the transaction**. The checkout and its transactions remain.

## Legacy payment flow
`complete_checkout_with_payment` (line 1864) runs in three separate database transactions:

| Phase | What happens | If it fails |
|---|---|---|
| 1. `complete_checkout_pre_payment_part` | Locks the checkout, sets `completing_started_at`, validates, builds `order_data`, then reserves stock | A `ValidationError` calls `_complete_checkout_fail_handler`, which refunds or voids |
| 2. `_process_payment` → `gateway.process_payment` or `gateway.confirm` | **The charge happens here** | A `PaymentError` runs the fail handler **without the payment**, so no refund. A payment that became inactive is refunded or voided |
| 3. `complete_checkout_post_payment_part` → `_create_order` | **The order is created here** (line 819); the checkout is deleted | Only `InsufficientStock` and `GiftCardNotApplicable` refund or void |

If 3-D Secure or similar is required (`action_required`), no order is created until the client calls the mutation again.

## Ways to end up charged with no order

**Legacy flow:**
- **Any other error in phase 3** (tax or plugin error, `DatabaseError`, a bug): the order rolls back, the phase 2 charge stays committed, and there is no refund.
- **Process or pod dies between phases 2 and 3:** same result.
- **Gateway timeout or error after the provider actually charged:** phase 2 treats it as a failure and does not refund.
- **Refund or void fails:** `PaymentError` replaces the original error, and I saw no retry in this path.
- **Refund already ongoing** (`_is_refund_ongoing`): no order, and the response has no error.
- **3-D Secure never followed up:** if the provider captured anyway and the client doesn't call again, this mutation creates no order. The Stripe plugin's webhook (`_finalize_checkout` in `payment/gateways/stripe/webhooks.py`) can complete it, but it only logs a `ValidationError`.

**Transaction flow:**
- **Any completion failure**, or the storefront never calling `checkoutComplete`.
- **Safety nets, both dependent on channel settings:**
  - `automatic_checkout_completion_task` (`checkout/tasks.py`) retries completion for fully authorized checkouts, if `automatically_complete_fully_paid_checkouts` is on.
  - `transaction_release_funds_for_checkout_task` (`payment/tasks.py`) requests a refund or cancel after a TTL, if `release_funds_for_expired_checkouts` is on (off by default) and the checkout is eligible.

## What to check for this incident
1. Does an order exist with `checkout_token` equal to the checkout's ID? Note that `get_by_checkout_token` skips drafts.
2. Does the checkout still exist? Is `completing_started_at` still set? A leftover value suggests phase 2 or 3 was interrupted.
3. **Legacy:** check the `Payment` and its `Transaction` rows for a successful `CAPTURE` with no matching `REFUND` or `VOID`.
4. **Transaction:** check `TransactionItem.charged_value`, `authorize_status`, its events and the two channel settings above.
5. Search logs around the charge for the mutation error, `Tax app error for checkout`, `Automatic checkout completion failed` and `Failed to complete checkout`.

## Possible side bug
In `create_order_from_checkout`, the fail handler releases voucher usage and then re-raises inside `transaction.atomic()`. That should roll the release back, while the earlier usage increase stays committed. It would not cause a missing order, and it needs a test to confirm.