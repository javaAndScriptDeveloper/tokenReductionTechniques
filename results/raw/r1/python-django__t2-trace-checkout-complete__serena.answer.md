A customer can be charged with no order in several ways. On transaction checkouts, a failed `checkoutComplete` doesn't refund anything. On legacy payment checkouts, only some failures trigger a refund or void. This comes from reading the code; I ran nothing and changed nothing.

## Call flow

`CheckoutComplete.perform_mutation` (`saleor/graphql/checkout/mutations/checkout_complete.py`):
1. Loads the checkout. If it's gone, it returns the existing order found by `Order.objects.get_by_checkout_token`.
2. Validates the email, lines and addresses.
3. Calls `complete_checkout` (`saleor/checkout/complete_checkout.py:1729`).

`complete_checkout` refreshes prices and taxes, then picks the **transaction path** if any of these hold:
- the checkout is fully authorized
- it has `TransactionItem`s and no active `Payment`
- the channel allows unpaid orders
- the total is zero and the channel uses `TRANSACTION_FLOW`

Otherwise it takes the **legacy payment path**.

## Transaction path

`complete_checkout_with_transaction` → `_prepare_checkout_with_transactions` → `create_order_from_checkout` → `_create_order_from_checkout`.

- **Payment:** none is processed here. The money moved earlier, for example through `transactionInitialize` or `transactionProcess`.
- **Order creation:** `Order.objects.create` in `_create_order_from_checkout`. Lines, stock allocations, gift cards and the move of payments to the order happen in the same DB transaction, and then the checkout is deleted.
- **Failure:** the order rolls back and **nothing is refunded**. The checkout and its `TransactionItem`s remain.

## Legacy payment path

`complete_checkout_with_payment` runs three separate DB transactions:

| Phase | Functions | What happens |
|---|---|---|
| 1. Prepare | `complete_checkout_pre_payment_part`, `_get_order_data` | Validates, builds order data, reserves stock |
| 2. Charge | `_process_payment` → `gateway.confirm` or `gateway.process_payment` → `PluginsManager` | **The customer is charged here** |
| 3. Create order | `complete_checkout_post_payment_part` → `_create_order` | Creates the order, then `delete_checkouts` |

`_complete_checkout_fail_handler` clears `completing_started_at`, releases voucher usage, and calls `gateway.payment_refund_or_void` only if it is given a `payment`.

It refunds or voids on `InsufficientStock` or `GiftCardNotApplicable` in phase 3, on validation failures in phase 1, and on a payment found inactive after the charge.

## Ways to end up charged with no order (legacy)

- **Other errors in phase 3:** database errors, `PreorderAllocationError` or any unexpected exception get no refund.
- **Crash or DB error during phase 2:** the gateway may have charged while the local transaction record rolls back.
- **Gateway error or timeout:** `_process_payment` calls the fail handler *without* `payment`, so no refund is attempted.
- **3-D Secure:** the response is `confirmationNeeded=true`. No order exists until a second call or a gateway webhook completes it.
- **Refund already ongoing:** `_is_refund_ongoing` skips order creation and returns no order and no error.
- **Refund itself fails:** I saw no retry in this flow.

## Other completion routes

- **Stripe plugin webhooks:** `_finalize_checkout` calls `complete_checkout`. It refunds if variants are unavailable or the payment no longer covers the total. It only logs a `ValidationError` from completion.
- **`automatic_checkout_completion_task`:** only for channels that enable it, and only for fully authorized checkouts.
- **`orderCreateFromCheckout`:** also calls `create_order_from_checkout`.

## Safety nets

- `transaction_release_funds_for_checkout_task` can later refund or cancel stranded `TransactionItem` funds. It requires the channel setting `release_funds_for_expired_checkouts` and a refundable checkout past its TTL. It doesn't cover legacy `Payment`s.
- `delete_expired_checkouts` keeps checkouts whose transactions hold funds, but its query doesn't check legacy `Payment`s.

## For this incident

1. Look for an `Order` with `checkout_token` equal to the checkout's ID. The order may exist.
2. Check whether the checkout has `TransactionItem`s or a `Payment`, which tells you the likely path.
3. For legacy, inspect the payment's `Transaction` rows (`action_required`, `REFUND_ONGOING`, `REFUND`, `VOID`) and compare them with the gateway's own records.
4. Search logs around the completion time for tax, stock, voucher, gift card or database errors.

**Possible separate bug:** in `create_order_from_checkout`, the fail handler runs inside the `atomic()` block that then re-raises. Its voucher release looks like it gets rolled back, while the earlier usage increase stays committed. A test would confirm this.