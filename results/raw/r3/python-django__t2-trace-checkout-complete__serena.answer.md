# `checkoutComplete`: how a charge can end up without an order

This comes from reading the code only. I changed and ran nothing.

## Entry point

`CheckoutComplete.perform_mutation` (`saleor/graphql/checkout/mutations/checkout_complete.py`):

1. Loads the checkout. If it is gone but an order exists for its token, it returns that order.
2. Validates email, line availability and addresses (`validate_checkout_addresses`).
3. Calls `complete_checkout()` in `saleor/checkout/complete_checkout.py`.

`complete_checkout()` recalculates prices and taxes (`fetch_checkout_data`), then picks a path. It takes the **transaction path** if any of these is true, and the **legacy payment path** otherwise:

- the checkout is fully authorized
- it has `TransactionItem`s and no active `Payment`
- the channel has `allow_unpaid_orders`
- the total is zero and the channel uses the transaction flow

So a checkout with a legacy `Payment` can still take the transaction path, which never processes that payment.

## Transaction path

**No money moves during this call.** The payment app charged earlier, typically through `transactionInitialize`/`transactionProcess`.

- `complete_checkout_with_transaction` runs `_prepare_checkout_with_transactions`, which checks billing address, coverage, voucher, gift cards, shipping and channel.
- `create_order_from_checkout` locks the checkout with `select_for_update`.
- **The order is created** in `_create_order_from_checkout` (`Order.objects.create`). The same database transaction creates lines and allocations, moves payments and transactions to the order, and deletes the checkout.

**On failure**, the order is rolled back and **nothing is refunded inline**. The money stays as a `TransactionItem` on the checkout.

- The only automatic release is `transaction_release_funds_for_checkout_task` (`saleor/payment/tasks.py`, every 10 minutes).
- It requires `release_funds_for_expired_checkouts` on the channel (off by default), an expired TTL and an `automatically_refundable` checkout, among other filters.
- A `TaxDataError` raised in `create_order_from_checkout` isn't converted to a `ValidationError` here, so the client gets a generic error. `orderCreateFromCheckout` does handle it.

## Legacy payment path

`complete_checkout_with_payment` runs in **three separate database transactions**:

| Phase | What happens |
|---|---|
| 1 | Locks the checkout and sets `completing_started_at`. `complete_checkout_pre_payment_part` validates and builds `order_data`. Reserves stock. |
| 2 | **Payment is processed**: `_process_payment` calls `gateway.confirm` or `gateway.process_payment` (`saleor/payment/gateway.py`), which call the payment plugin. |
| 3 | `complete_checkout_post_payment_part` calls `_create_order` (**order created**), then deletes the checkout. No order yet if the gateway needs further action, such as 3DS, or a refund is ongoing. |

**On failure**, `_complete_checkout_fail_handler` calls `gateway.payment_refund_or_void`, but only if it is given the payment.

| Failure | Refund or void? |
|---|---|
| Validation in phase 1 (`_prepare_checkout_with_payment`, `_get_order_data`) | Yes |
| Payment became inactive during processing | Yes |
| `InsufficientStock` or `GiftCardNotApplicable` in phase 3 | Yes |
| `_process_payment` raises `PaymentError` | **No** |
| Any other exception in phase 3 (database error, bug) | **No** |
| Worker killed after the charge | **No** |
| Mutation-level or tax checks fail before the service call, e.g. on the second 3DS call | **No** |

## Likely causes to check

1. **Legacy: unhandled error after phase 2.** The charge is committed, the order is rolled back and nothing refunds it.
2. **Legacy: worker killed, or database failure, during phase 2.** The PSP may have charged while Saleor's `Transaction` record was rolled back.
3. **Legacy: gateway timeout or error response** after the PSP actually took the money.
4. **Refund attempted but failed.** `PaymentError` from the refund replaces the original error.
5. **Transaction flow: `checkoutComplete` never called or failed.** Automatic completion only helps if the channel enables `automatically_complete_fully_paid_checkouts`. Its task logs `ValidationError`s as warnings.
6. **Expired checkout.** `delete_expired_checkouts` spares checkouts with funds in `TransactionItem`s, but doesn't check legacy `Payment`s. Their `checkout` link just becomes null.

## What to look at for this customer

- **Order:** search by `checkout_token` first. The order may exist even though the client saw an error.
- **Payment records:** for legacy, check `Payment.charge_status`, `is_active`, `to_confirm` and its `Transaction` rows (including failed refunds). For transactions, check `TransactionItem` and `TransactionEvent`.
- **Checkout:** a leftover `completing_started_at` suggests a legacy completion that was interrupted or raised.
- **PSP:** compare with its records, since Saleor's may be missing.
- **Stripe:** `_finalize_checkout` in `saleor/payment/gateways/stripe/webhooks.py` also completes checkouts, so check webhook delivery and logs.

I haven't checked whether retrying `checkoutComplete` could charge twice, so verify that for your gateway before retrying.