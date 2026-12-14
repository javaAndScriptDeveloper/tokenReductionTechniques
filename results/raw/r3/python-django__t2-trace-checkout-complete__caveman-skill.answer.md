Customer can be charged with no order on both paths. **Transaction path never auto-refunds.** Legacy path refunds only on some failures. Findings from reading code only; nothing run or changed. Paths relative to `saleor/`.

## Entry: `CheckoutComplete.perform_mutation`
`graphql/checkout/mutations/checkout_complete.py`

1. `get_checkout`. If checkout gone but order exists for token (`Order.objects.get_by_checkout_token`), return that order.
2. Check email, lines and variant availability, then `validate_checkout_addresses` (includes shipping check).
3. Call `complete_checkout` (`checkout/complete_checkout.py:1729`).

`complete_checkout` refreshes prices (`fetch_checkout_data`), raises on `tax_error`, then picks path. **Transaction path** if any of:
- `authorize_status == FULL`
- transactions exist and no active `Payment`
- channel `allow_unpaid_orders`
- zero total with `TRANSACTION_FLOW`

Else **legacy path**. So with `allow_unpaid_orders`, a legacy `Payment` is never processed here, only attached to order.

## Transaction path
`complete_checkout_with_transaction` → `_prepare_checkout_with_transactions` → `create_order_from_checkout` → `_create_order_from_checkout`

- **No payment here.** Money moved earlier via payment app (`transactionInitialize` / `transactionProcess`).
- Order created in `_create_order_from_checkout` under `select_for_update` on checkout: order, lines, stock allocations, gift cards, then move `payment_transactions` to order. `delete_checkouts` runs in same DB transaction. `order_created` and email go `on_commit`.
- **On failure:** order rolls back, checkout and `TransactionItem` stay. `_complete_checkout_fail_handler` gets no `payment`, so **no refund or void**.

## Legacy path
`complete_checkout_with_payment` (`:1864`), three separate DB transactions:

1. **Pre-payment:** lock checkout, set `completing_started_at`, run `complete_checkout_pre_payment_part` (`clean_checkout_payment`, `_prepare_checkout`, `_get_order_data`), reserve stock.
2. **Payment:** `_process_payment` → `payment/gateway.py` `confirm` (if `to_confirm`) or `process_payment` → plugin. Commits on its own.
3. **Order:** `complete_checkout_post_payment_part` → `_create_order` (`:777`), then `delete_checkouts`.

What happens to money:

| Failure | Refund/void? |
|---|---|
| Validation error in step 1 | Yes |
| Gateway declines in step 2 | No (handler gets no `payment`) |
| Payment became inactive during step 2 | Attempted, but `can_refund`/`can_void` decide |
| `InsufficientStock` or `GiftCardNotApplicable` in step 3 | Yes, `payment_refund_or_void` |
| Any other exception, DB error, pod killed, timeout after step 2 | **No** |
| 3DS: `action_required`, client never calls again | No order, no refund from this code |
| `REFUND_ONGOING` exists | Returns `order: null`, no error |

Refund call itself can raise `PaymentError`. Fail handler does not catch it, so refund can fail and hide the original error.

## Failures before any handler (both paths)
Unavailable variant, no lines, bad address, tax error: raised in mutation or early in `complete_checkout`. **No refund**, even if customer already charged.

## Other routes to an order
- **Stripe webhook:** `payment/gateways/stripe/webhooks.py::_finalize_checkout` calls `complete_checkout`. `ValidationError` is only logged at info level.
- **Beat task:** `trigger_automatic_checkout_completion_task` → `automatic_checkout_completion_task` (`checkout/tasks.py`). Only for channels with `automatically_complete_fully_paid_checkouts`, `authorize_status=FULL`, email or user, billing address, total > 0. Failure logs warning.
- **`orderCreateFromCheckout`:** app mutation, same `create_order_from_checkout`.

## Incident checklist
1. Find checkout by token. Still exists? Any `Order` with that `checkout_token`?
2. `TransactionItem` or `Payment` attached? That tells the path.
3. Transaction path: check `authorize_status`. Not `FULL` (underpaid, total changed) means completion is rejected unless unpaid orders allowed. Also check whether storefront ever called `checkoutComplete`, and channel auto-complete setting.
4. Legacy path: check `Transaction` rows for `CAPTURE`/`AUTH` with no `REFUND`/`VOID`. `completing_started_at` still set suggests flow died mid-way (crash or unhandled error).
5. Logs: "Automatic checkout completion failed", "Failed to complete checkout".

## Side finding (inferred, not tested)
In `create_order_from_checkout`, fail handler runs inside `transaction.atomic()` and then re-raises, so its voucher release gets rolled back. Voucher usage was increased in an earlier committed block, so it likely stays consumed after a failed completion. Not a charge problem, worth a test.