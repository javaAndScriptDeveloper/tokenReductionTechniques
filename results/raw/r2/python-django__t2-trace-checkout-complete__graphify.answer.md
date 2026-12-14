## What happens in `checkoutComplete`

A customer can be charged with no order created, and several paths don't refund automatically. This comes from reading the code; I ran no tests, changed nothing and haven't looked at any incident data.

### 1. Mutation
`CheckoutComplete.perform_mutation` (`saleor/graphql/checkout/mutations/checkout_complete.py:242`):
- If the checkout is already gone, it returns the existing order found by `Order.objects.get_by_checkout_token`.
- Otherwise it validates email, variant availability, lines and addresses (`validate_checkout_addresses`).
- It then calls `complete_checkout` (`saleor/checkout/complete_checkout.py:1729`).

A failure in these checks returns an error **without refunding or voiding anything**.

### 2. Routing in `complete_checkout`
It first recalculates prices (`fetch_checkout_data`); a tax app error stops here, also with no refund. It takes the **transaction flow** if any of these is true:
- the checkout is fully authorized
- it has `TransactionItem`s and no active `Payment`
- the channel has `allow_unpaid_orders`
- the total is zero and the channel uses `TRANSACTION_FLOW`

Otherwise it takes the **legacy payment flow**.

### 3a. Transaction flow
`complete_checkout_with_transaction` → `_prepare_checkout_with_transactions` → `create_order_from_checkout` → `_create_order_from_checkout`

- **Payment:** nothing is charged here. The money moved earlier, through the payment app (`transactionInitialize`/`transactionProcess` or event reports).
- **Order:** `Order.objects.create` at line 1483, under a checkout row lock. Transactions and payments are moved to the order, and the checkout is deleted.
- **Failure:** the order writes roll back and **no refund or cancel is requested**. The money stays on the `TransactionItem`, attached to the checkout.

### 3b. Legacy payment flow
`complete_checkout_with_payment` runs three separate database transactions:

| Phase | What it does | On failure |
|---|---|---|
| 1. `complete_checkout_pre_payment_part` | Checks payment coverage (`clean_checkout_payment`), builds order data, reserves stock | Calls `payment_refund_or_void` for validation errors in preparation or order data |
| 2. `_process_payment` → `gateway.confirm` or `gateway.process_payment` | **The charge happens here**, through the plugin | A failed result raises `PAYMENT_ERROR`, **with no refund**. A payment that became inactive is refunded |
| 3. `complete_checkout_post_payment_part` → `_create_order` (line 777) | **Creates the order**, allocates stock, deletes the checkout | Refunds or voids **only for `InsufficientStock` and `GiftCardNotApplicable`** |

The refund goes through `_complete_checkout_fail_handler` → `gateway.payment_refund_or_void` (`saleor/payment/gateway.py:546`).

## Likely causes of "charged, no order"

**Legacy payments**
1. **Unhandled error in phase 3** (database error, tax error, bug, timeout). The order rolls back, but the phase 2 charge is already committed and nothing refunds it.
2. **Crash or database error during phase 2, after the provider charged.** The `Transaction` record rolls back, so Saleor may show no charge at all.
3. **Provider charged but the response was lost.** It's recorded as a failed transaction and not refunded.
4. **3-D Secure or other extra step.** The mutation returns `confirmationNeeded=true` with no order. If the storefront never calls again, only a gateway webhook can finish it (Stripe has `_finalize_checkout`).
5. **The refund itself fails.** `refund` raises `PaymentError`, and I saw no retry in this path.
6. **A refund is already ongoing** (`_is_refund_ongoing`). The response has no order and no error.

**Transaction payments**

7. **`checkoutComplete` is never called or keeps failing** (stock, voucher, gift card, address, tax).

## Safety nets for transaction payments
- **Automatic completion** (`trigger_automatic_checkout_completion_task`): only if the channel has `automatically_complete_fully_paid_checkouts`, and only for fully authorized checkouts that meet its other filters.
- **Fund release** (`transaction_release_funds_for_checkout_task`): requests a refund or cancel after a time limit, only if the channel has `release_funds_for_expired_checkouts`. That setting defaults to off in the model.
- **Expiry:** `delete_expired_checkouts` keeps checkouts whose transactions hold or are waiting on funds, so the evidence should still be there.

## What to check for this customer
1. **Payment type:** `TransactionItem` or `Payment`?
2. **Order:** search by `checkout_token`, in case it exists and the storefront just didn't receive it.
3. **Checkout:** if it still exists, check `authorize_status`, `charge_status` and `completing_started_at`. A leftover `completing_started_at` means phase 1 committed but the flow never finished cleanly.
4. **Records:** compare `Transaction` rows or `TransactionEvent`s with the provider's dashboard.
5. **Logs:** look for errors around the call, especially "Unable to void/refund" or gateway errors.