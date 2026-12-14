A charge without an order is possible on both payment paths. This comes from reading the code only; I ran and changed nothing.

## Call flow

1. **Mutation:** `CheckoutComplete.perform_mutation` (`saleor/graphql/checkout/mutations/checkout_complete.py`).
   - It loads the checkout. If the checkout is gone but an order exists for its token, it returns that order.
   - It checks the email, lines, variant availability and addresses, then calls `complete_checkout()`.
2. **Router:** `complete_checkout()` (`saleor/checkout/complete_checkout.py:1729`) refreshes prices and taxes, then picks a path.
   - It takes the **transaction path** if any of these holds: the checkout is fully authorized; it has `payment_transactions` and no active legacy `Payment`; the channel allows unpaid orders; or the total is zero and the channel uses `TRANSACTION_FLOW`.
   - Otherwise it takes the **legacy payment path**.

## Transaction path

`checkoutComplete` moves no money here. The charge happened earlier, through `transactionInitialize`/`transactionProcess` or a payment app.

- `complete_checkout_with_transaction` runs `_prepare_checkout_with_transactions`, which checks billing address, full authorization, voucher, gift cards, shipping and taxes.
- `create_order_from_checkout` locks the checkout and calls `_create_order_from_checkout`. That creates the `Order`, lines and allocations, and moves payments and transactions to the order. The checkout is then deleted, all in one DB transaction.

**On failure** (not fully paid, out of stock, voucher, gift card, tax error), order creation rolls back and **nothing is refunded**. The checkout survives with its `TransactionItem`s. The money is returned or turned into an order only by:
- a retry;
- `automatic_checkout_completion_task`, if the channel enables it and the checkout is fully authorized;
- `transaction_release_funds_for_checkout_task`, if the channel has `release_funds_for_expired_checkouts`, after its TTL.

## Legacy payment path

`complete_checkout_with_payment` runs **three separate DB transactions**:

| Phase | What happens | On failure |
|---|---|---|
| 1. `complete_checkout_pre_payment_part` | Sets `completing_started_at`, validates, builds `order_data`, reserves stock | `ValidationError` leads to refund or void |
| 2. `_process_payment` | **Charge happens here**: `gateway.confirm` or `gateway.process_payment` | `PaymentError` releases state, with no refund |
| 3. `complete_checkout_post_payment_part` | **`_create_order` creates the order**, then the checkout is deleted | Only `InsufficientStock` and `GiftCardNotApplicable` refund |

The refund or void is done by `_complete_checkout_fail_handler`, via `gateway.payment_refund_or_void`. A payment found inactive after phase 2 also goes through it.

## Where a legacy charge can be left without an order

- **Any other exception in phase 3**, such as a `DatabaseError`, deadlock or bug: the order rolls back and no refund is attempted.
- **Pod killed between phases 2 and 3:** the charge is committed, but there is no order.
- **`DatabaseError` in phase 2 after the gateway call:** the provider has charged, but Saleor's `Transaction` record may be rolled back.
- **The refund itself fails:** `refund()` raises `PaymentError`, which replaces the original error. I saw no automatic retry.
- **Checkout disappears between phases:** with no matching order, it returns `order: null` without refunding.
- **No order and no error:** this happens with `confirmationNeeded` (e.g. 3-D Secure never finished) or an ongoing refund (`_is_refund_ongoing`).
- **Gateway reports failure but did charge** (e.g. a timeout): no refund is attempted.
- **Failure before the router reaches this path** (mutation checks, tax error): a payment already captured on the client side is not refunded.

The Stripe plugin has a second route: its webhook `_finalize_checkout` also calls `complete_checkout`, so a charge can still become an order without the storefront. It refunds if the total now exceeds the payment or variants are unavailable.

## What to check for this customer

1. **Order:** search `Order.checkout_token` for the checkout token, to rule out an order that exists but wasn't shown to the customer.
2. **Path:** see whether there is a `TransactionItem` (transaction path) or a `Payment` with `Transaction` rows (legacy).
3. **Legacy records:** look for a successful capture with no later refund or void, and for failed refund rows.
4. **Checkout:** if `completing_started_at` is still set, completion probably died or hit an unhandled error partway.
5. **Provider and logs:** compare the provider's record with Saleor's, and look for errors at the time of the charge.

Before retrying a legacy checkout that is already charged, check how that gateway handles repeats. `_process_payment` may call it again, and I did not verify that this can't double-charge.