A charge without an order is possible on both payment flows. On the legacy plugin flow the money moves before the order is created and only some failures undo it. On the transaction flow `checkoutComplete` never moves money and never refunds it. I traced this by reading the code; I ran and changed nothing.

## Entry point
`CheckoutComplete.perform_mutation` (`saleor/graphql/checkout/mutations/checkout_complete.py:242`):
1. Loads the checkout. If it's gone but an order exists for its token, it returns that order.
2. Validates email, line availability, lines and addresses.
3. Calls `complete_checkout()` in `saleor/checkout/complete_checkout.py:1729`.

**These step 2 checks raise without any refund**, even if the customer has already paid (e.g. after 3-D Secure or `transactionInitialize`). So does the tax-app error check at the top of `complete_checkout`.

## Routing
`complete_checkout` takes the **transaction flow** if any of these is true, and the **legacy flow** otherwise:
- `authorize_status == FULL`
- there are transactions and no active legacy `Payment`
- the channel has `allow_unpaid_orders`
- the total is zero and the channel uses `TRANSACTION_FLOW`

## Transaction flow
The charge happened earlier, via `transactionInitialize`/`transactionProcess` and the payment app.

`complete_checkout_with_transaction` → `_prepare_checkout_with_transactions` → `create_order_from_checkout` → `_create_order_from_checkout`

- The **order is created** by `Order.objects.create` inside a transaction holding a lock on the checkout. Payments and `TransactionItem`s move to the order, and the checkout is deleted.
- **On failure** (authorization, voucher, gift card, stock, tax), the order rolls back. The `TransactionItem` stays charged on the checkout. `_complete_checkout_fail_handler` is called without a `payment`, so it refunds nothing.

## Legacy payment flow
`complete_checkout_with_payment` runs three separate database transactions:

| Phase | What happens |
|---|---|
| 1 | `complete_checkout_pre_payment_part` validates and builds `order_data`, then stock is reserved |
| 2 | `_process_payment` → `gateway.process_payment` or `gateway.confirm` (`saleor/payment/gateway.py`). **The charge happens here** and is committed |
| 3 | `complete_checkout_post_payment_part` → `_create_order`. **The order is created here** and the checkout deleted |

Refund or void (`gateway.payment_refund_or_void`) happens when:
- phase 1 validation fails
- the payment became inactive during phase 2
- phase 3 raises `InsufficientStock` or `GiftCardNotApplicable`

## Where a legacy charge can be left without an order
- **Other phase 3 failures:** a database error, a killed pod, or any other exception rolls back or skips the order. Phase 2 is already committed, and nothing refunds it.
- **Checkout gone after payment:** if phase 2 or 3 can't find the checkout or an order for it, the mutation returns `order: null` with no error and no refund.
- **Gateway reports failure:** `_process_payment` doesn't refund. A timeout where the provider did charge would end up here.
- **3-D Secure:** `confirmationNeeded=true` creates no order. If the storefront never calls again, only a provider webhook can finish it. In the gateways I searched, only Stripe's does (`_finalize_checkout`).
- **Refund already ongoing:** `_is_refund_ongoing` silently skips order creation.
- **Refund itself fails:** I saw no retry in the fail handler.

## What may rescue or bury it later
- `automatic_checkout_completion_task` retries completion for fully authorized checkouts, if the channel enables it.
- `transaction_release_funds_for_checkout_task` cancels or refunds abandoned transaction funds, only if the channel has `release_funds_for_expired_checkouts`.
- `delete_expired_checkouts` keeps checkouts with funded `TransactionItem`s, but **not** ones with only a legacy `Payment`. Those can be deleted, leaving a charged `Payment` with neither checkout nor order.

## For the incident
1. Find whether the charge is a `TransactionItem` or a `Payment`.
2. **`TransactionItem`:** check the checkout's `authorize_status`, the channel settings above, and whether `checkoutComplete` was called and what error it returned.
3. **`Payment`:** check `charge_status`, `is_active`, `to_confirm` and its `Transaction` rows. A `completing_started_at` still set on the checkout suggests completion died between phase 1 and the end of phase 3.
4. **Either way:** look for an `Order` with that `checkout_token` before refunding.

A missing `Transaction` row doesn't rule out a charge: a database failure during phase 2 can roll the record back after the provider has taken the money.