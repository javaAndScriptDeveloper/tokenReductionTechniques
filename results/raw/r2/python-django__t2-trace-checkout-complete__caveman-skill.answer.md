Traced `checkoutComplete`. Main finding: several paths leave money taken with no order, and no automatic refund on them. Static read only; nothing run or changed. Paths relative to `saleor/`.

## Entry
`CheckoutComplete.perform_mutation` (`graphql/checkout/mutations/checkout_complete.py:242`):
1. `get_checkout`. If checkout gone, `Order.objects.get_by_checkout_token` returns existing order as success.
2. Validates email, lines, variant availability, addresses.
3. Calls `complete_checkout` (`checkout/complete_checkout.py:1729`).

`complete_checkout` refreshes prices and taxes (`fetch_checkout_data`), then routes. **Transaction flow** if any of:
- `authorize_status == FULL`
- transactions exist and no active `Payment`
- channel `allow_unpaid_orders`
- total is zero and channel uses `TRANSACTION_FLOW`

Else **legacy payment flow**.

## Transaction flow
`complete_checkout_with_transaction` → `_prepare_checkout_with_transactions` → `create_order_from_checkout` → `_create_order_from_checkout`.

- **No payment processing here.** Payment app already authorized or charged; recorded as `TransactionItem`.
- Order created by `Order.objects.create` in `_create_order_from_checkout`, under checkout row lock. Lines, allocations, gift cards, moving payments and transactions to order, checkout delete: same DB transaction.
- **On failure: no immediate refund or void.** `_complete_checkout_fail_handler` gets no `payment`. Order rolls back, checkout and `TransactionItem` stay.
- Later safety net: `transaction_release_funds_for_checkout_task` (`payment/tasks.py`) requests refund or cancel from the app. Only if channel has `release_funds_for_expired_checkouts`, TTL passed, checkout `automatically_refundable`, `authorize_status` PARTIAL or FULL, and other filters pass. `delete_expired_checkouts` keeps checkouts holding funds.

## Legacy payment flow
`complete_checkout_with_payment`, three separate DB transactions:
1. **Prepare** (checkout locked): `complete_checkout_pre_payment_part` → `_prepare_checkout_with_payment` (`clean_checkout_payment`), `_get_order_data`. Then temporary stock reservation. Failure here → `payment_refund_or_void`.
2. **Pay** (checkout and payment locked): `_process_payment` → `gateway.confirm` or `gateway.process_payment` → plugin manager. Commits `payment.Transaction`. Payment went inactive meanwhile → refund.
3. **Create order**: `complete_checkout_post_payment_part` → `_create_order` → `delete_checkouts`. `order_created` and confirmation email run `on_commit`.

In step 3, **only `InsufficientStock` and `GiftCardNotApplicable` refund or void.**

## Where "charged, no order" can happen
Legacy:
- Pod killed or request times out between step 2 commit and step 3 commit.
- Any other exception in `_create_order`, including `DatabaseError`: order rolls back, charge stays.
- Gateway charged but response lost or errored: `_process_payment` calls fail handler **without `payment`**, so no refund.
- DB failure after gateway call but before step 2 commits: charge may have no local `Transaction`.
- Refund itself fails: `PaymentError` replaces original error; I saw no retry on this path.
- `action_required` (e.g. 3DS): no order until `checkoutComplete` called again. Customer never returns → relies on gateway webhook.
- `_is_refund_ongoing` true: returns no order, no error.

Transaction flow:
- App charged, storefront never called `checkoutComplete` or it failed: not fully authorized, voucher or gift card invalid, out of stock, tax error, inactive channel.

## Other order creators
- `automatic_checkout_completion_task` (`checkout/tasks.py`): retries fully authorized checkouts if channel has `automatically_complete_fully_paid_checkouts`.
- Stripe plugin webhook `_finalize_checkout` (`payment/gateways/stripe/webhooks.py`): calls `complete_checkout`; only logs `ValidationError`.
- `orderCreateFromCheckout` mutation: calls `create_order_from_checkout` directly.

## Check for this incident
1. `Order` by `checkout_token`. Order may exist even if client saw error (`on_commit` hook failure).
2. Which flow: `TransactionItem` + `TransactionEvent`, or `Payment` + `Transaction`, on that checkout.
3. Checkout `completing_started_at`: still set suggests legacy completion died mid-way (inference: success and handled failures clear it).
4. Logs around that time for pod restart, timeout, DB error, "Failed to complete checkout", "Unable to refund".
5. Gateway dashboard against local records, then channel settings above.