Traced by reading code only; nothing run or changed. Paths relative to `saleor/`.

## Entry: `CheckoutComplete.perform_mutation`
`graphql/checkout/mutations/checkout_complete.py`

1. `get_checkout`. If checkout gone, `Order.objects.get_by_checkout_token` returns existing order (idempotent retry).
2. Validate email, variant availability, lines, then `validate_checkout_addresses` (includes shipping method).
3. Call `complete_checkout()` in `checkout/complete_checkout.py`.

Failures in step 2 raise **without any refund or void**.

## Routing: `complete_checkout`
Runs `fetch_checkout_data`; `tax_error` raises here, also no refund. Then picks **transaction flow** if any of:
- `authorize_status == FULL`
- has `payment_transactions` and no active legacy `Payment`
- `channel.allow_unpaid_orders`
- total is zero and channel uses `TRANSACTION_FLOW`

Otherwise **legacy payment flow**.

## Transaction flow
`complete_checkout_with_transaction` → `_prepare_checkout_with_transactions` → `create_order_from_checkout` → `_create_order_from_checkout`.

- **No payment processing here.** Money moved earlier, recorded on `TransactionItem`.
- Order created by `Order.objects.create` in `_create_order_from_checkout`, under `select_for_update` on checkout. Same function allocates stock and moves payments/transactions to order.
- **On failure: no refund, no void.** `_complete_checkout_fail_handler` gets no payment. `TransactionItem` stays on checkout.
- Typical failures: `CHECKOUT_NOT_FULLY_PAID` (e.g. total changed after charge), voucher, gift card, stock, `TaxDataError`.

## Legacy flow: `complete_checkout_with_payment`
Three separate DB transactions:

| Phase | Work | On failure |
|---|---|---|
| 1 | `complete_checkout_pre_payment_part`: `clean_checkout_payment`, `_get_order_data`; then `_reserve_stocks_without_availability_check` | `ValidationError` → `payment_refund_or_void` |
| 2 | `_process_payment` → `gateway.confirm` or `gateway.process_payment` (**charge happens here**) | `PaymentError` → fail handler **without payment**, no refund. Payment made inactive meanwhile → refund/void |
| 3 | `complete_checkout_post_payment_part` → `_create_order` (**order created here**), then `delete_checkouts` | only `InsufficientStock` and `GiftCardNotApplicable` → refund/void |

## Ways to get "charged, no order"
Legacy:
1. **Phase 3 raises anything else** (DB error, tax error, bug). Phase 2 already committed, so charge stays, nothing refunds.
2. **Process dies** (pod killed) between phases 2 and 3: same result, `completing_started_at` left set. Dies inside phase 2 after gateway charged: DB rolls back, possibly no local record of charge.
3. **Gateway timeout or bad response after real charge.** `_fetch_gateway_response` turns it into failed transaction; no refund.
4. **Refund itself fails.** `PaymentError` from `gateway.refund`/`void` is not caught by fail handler, replaces original error. I saw no retry on this path.
5. **Refund/void silently skipped** when `payment.can_refund()` and `can_void()` are both false (e.g. pending charge).
6. **3DS / `action_required`:** returns `confirmationNeeded=true`, no order until second call. Storefront never calls back → no order.
7. **`_is_refund_ongoing`:** returns `order=None` with `confirmation_needed=false` and no error.

Transaction flow: any failure above, or storefront never calls `checkoutComplete`.

## Recovery paths
- `transaction_release_funds_for_checkout_task` (`payment/tasks.py`, every 10 min): requests cancel/refund for transactions on abandoned checkouts. Only if channel has `release_funds_for_expired_checkouts`, TTL passed, checkout `automatically_refundable`. Does not cover legacy `Payment`.
- `automatic_checkout_completion_task` (`checkout/tasks.py`): retries fully authorized checkouts if channel enables it.
- Stripe plugin webhook (`payment/gateways/stripe/webhooks.py`) can complete checkout or refund.
- `delete_expired_checkouts` keeps checkouts whose transactions hold funds, so evidence survives.

## Side bug
`complete_checkout_pre_payment_part` does `return order` on `Checkout.DoesNotExist`, but caller unpacks three values → `TypeError`.

## For this incident
Check first:
- Does checkout still exist?
- `TransactionItem` or `Payment`? Which `charge_status` and `Transaction` rows?
- `completing_started_at` set? (points to crash or phase 3 error)
- Any order with that `checkout_token`?
- Logs for "Error encountered while executing payment gateway" or uncaught exception from `checkoutComplete`.