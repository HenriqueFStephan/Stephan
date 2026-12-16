# Payments research: PIX, Boleto, Credit card

Research date: 7 Dec 2026. Status: **research only, no code written yet.**

Everything below comes from the providers' own pages and from public comparison articles. Rates change often and some are negotiated, so confirm the exact numbers when signing up. Where the sources disagree, that is noted.

## 1. Summary (TL;DR)

- **InfinitePay does not cover our requirements.** Its API supports PIX and credit card only. It has **no boleto**, and its payment page **cannot be embedded or styled**. The customer always leaves our site.
- **Mercado Pago ("Checkout Transparente") covers all three methods** on a payment page we build ourselves, with a sandbox and refunds through the API. It costs more per sale and needs more development.
- **Asaas** looks like a strong third candidate: all three methods, a sandbox, recurring billing, and some of the lowest published fees. Its weak point is slow card payout.
- The deciding questions are in [section 7](#7-questions-to-debate).

## 2. InfinitePay

### 2.1 How the integration works ("Checkout Integrado")

1. The customer places an order on our site.
2. Our FastAPI backend calls `POST https://api.checkout.infinitepay.io/links` with:
   - `items` (prices in **cents**, so R$ 10,00 is `1000`)
   - `order_nsu` (our own order ID)
   - `redirect_url` (where the customer returns after paying)
   - `webhook_url` (where InfinitePay reports status changes)
3. The response contains a URL on **InfinitePay's domain**. We redirect the customer there.
4. The customer pays with PIX or card (up to 12x) and clicks "Continuar" to return to our `redirect_url`.
5. InfinitePay calls our webhook. Before releasing the order, we confirm with `POST /payment_check` (the webhook is **not signed**, so it can be forged).

Setup is free: enable "Checkout Integrado" in the InfinitePay app or web account, then optionally create an API key (needed for per-link options such as PIX discount, expiry and single-use links).

### 2.2 Can we use a custom payment page on our site?

**No.** Per their own documentation:

- The page cannot be embedded in an iframe or modal.
- Layout, colours and domain cannot be customised.
- There is no checkout transparente, no SDK and no card tokenization.
- There is no API that returns the PIX code or QR code.

The flow is always: create a link, redirect, return, then update the order from the webhook.

### 2.3 Limits

| Area | Status |
|---|---|
| Boleto | **Not available** in the checkout API. The separate "Gestão de Cobranças" tool is also PIX and card only. |
| Refunds and cancellation | Not via API. Done manually in the app or web account. |
| Recurring charges | Not available through the API. |
| Split payments and subaccounts | Not available. |
| Sandbox | **None.** Testing means a real R$ 1,00 payment, refunded by hand. |
| Webhook signature | None. Always verify with `/payment_check`. |
| Saved cards | Not supported. |
| Link lookup by order number | Not supported. We must store the returned URL ourselves. |
| Official platform plugins | None (not relevant for a custom backend). |
| Re-use of links | By default a link accepts multiple payments and never expires. Use `single_payment` and `valid_until` (both need the API key). |

### 2.4 Cost (published rates)

| Method | Rate | Payout |
|---|---|---|
| PIX | **Free** | Instant |
| Card, 1x | 4,20% | Next business day |
| Card, 1x ("Receba na Hora") | 5,49% | Within seconds |
| Card, 12x | 16,66% | Next business day |
| Card, 12x ("Receba na Hora") | 18,29% | Within seconds |

No monthly fee. The 12x rate already includes early receipt of all installments.

## 3. Mercado Pago (the "Mercado Livre" option)

Mercado Pago is the payments arm of Mercado Livre. A seller account can be created with a Mercado Pago or Mercado Livre user.

### 3.1 Two relevant products

| | Checkout Pro | **Checkout Transparente** (Checkout API) |
|---|---|---|
| Where the customer pays | Mercado Pago's page (redirect) | **Our own page, our own domain** |
| Effort | Low | High (front end and back end) |
| Methods | Card, PIX, boleto, plus Mercado Pago balance and credit line | Card, PIX, boleto, Caixa virtual debit |

### 3.2 How Checkout Transparente works

1. Our Angular page loads Mercado Pago's SDK and shows the payment form.
2. Card data is **tokenized in the browser** by the SDK. Our server never sees the real card number, which keeps our PCI scope small.
3. Our FastAPI backend sends the token (or a PIX or boleto request) to Mercado Pago's API.
4. Mercado Pago returns approved, rejected or pending in real time, and notifies us by webhook for PIX and boleto.
5. Needs a PIX key registered on the seller account to offer PIX.

### 3.3 Cost (published rates for their checkouts)

| Method | Rate | Payout |
|---|---|---|
| PIX | 0,99% | Instant |
| Card | 4,98% | Instant |
| Card | 4,48% | 14 days |
| Card | 2,95% to 3,99% | 30 days |
| Boleto | about R$ 3,49 to R$ 3,99 | Up to 3 days |

No monthly fee. **The sources disagree:** Mercado Pago's own pages differ on the 30-day card rate, the boleto fee and the maximum instalments. The rate that applies is the one shown in the seller account under "Seu negócio > Custos".

## 4. Side-by-side comparison

| | InfinitePay | Mercado Pago (Transparente) |
|---|---|---|
| PIX | Free | 0,99% |
| Boleto | **Not available** | Yes, about R$ 3,49 to R$ 3,99 |
| Card 1x | 4,20% (next business day) | 4,98% instant, lower if we wait |
| Payment page | Their page, not embeddable or styleable | **Our own page** |
| Refunds via API | No | Yes |
| Recurring charges | No | Yes |
| Sandbox | No | Yes |
| Integration work | Small (about two endpoints) | Larger (SDK form, three payment flows, webhooks) |

Per sale of R$ 200 (illustrative): PIX costs R$ 0 on InfinitePay and about R$ 1,98 on Mercado Pago. Card at 1x costs about R$ 8,40 on InfinitePay (next business day) and about R$ 9,96 on Mercado Pago (instant).

## 5. Other options worth a look

| Provider | PIX | Boleto | Card 1x | Notes |
|---|---|---|---|---|
| **Asaas** | about R$ 1,59 to R$ 1,99 flat | about R$ 1,59 to R$ 1,99 flat | about 2,99% + R$ 0,49 | Payout about 32 days; early receipt costs about 1,25% per month. Sandbox, recurring, split, subaccounts and refunds via API. Promotional rates for the first 3 months. |
| **Efí Bank** | about 1,19% | about R$ 3,45 | about 3,49% | Card payout up to 31 days. |
| **Pagar.me (Stone)** | 0,99% | not published | 4,19% | Payout about 1 to 2 days; new sellers may have payouts held up to 30 days for review. |
| **Stripe** | about 1,19% (by invitation) | about R$ 3,45 | about 3,99% + R$ 0,39 | Strong developer experience; PIX availability is limited. |

Trade-offs to keep in mind:

- A **flat fee** (Asaas) is very cheap on large tickets but expensive on small ones. A flat R$ 1,59 on a R$ 50 PIX is about 3,2%.
- A **long card payout** (30 days) lowers the fee but ties up cash.

## 6. Fit with our stack

Current stack: Angular 16 frontend, FastAPI backend, PostgreSQL on the same machine, nginx proxying `/api/v1`.

If we use a transparent checkout (Mercado Pago or Asaas), the work looks like this:

- A new `payments` router in `backend/app/api/v1/`, included from `backend/app/main.py`.
- A webhook endpoint (public HTTPS, fast 2xx response, idempotent handling).
- An orders and payments table in PostgreSQL.
- A new payment route in `frontend/src/app/app.routes.ts`, calling the API through `core/api.service.ts`.
- Provider secrets stay on the server only, never in the frontend (same rule as for the studio secrets).
- Any change to a public page also requires the `/studio` update described in the project skill.

If we use InfinitePay, the frontend work is minimal (a redirect and a "thank you" page), but we still need the backend router, the webhook and the order table.

## 7. Questions to debate

1. Is a payment page on **our own site** a hard requirement, or is a redirect acceptable?
2. Is **boleto** a hard requirement? If yes, InfinitePay alone is ruled out.
3. What **ticket size and monthly volume** do we expect? This decides between percentage fees and flat fees.
4. Do we need **subscriptions or recurring charges** now or later?
5. How important is **instant card payout** versus lower fees with a 14 to 32 day wait?
6. Do we have a **CNPJ**, or would this start on a CPF account? Fees and limits can differ.
7. Are we willing to run **two providers** (for example InfinitePay for PIX and card, plus another for boleto)? This is cheaper on paper but doubles the integration and reconciliation work.

## 8. Sources

- [InfinitePay home and fee tables](https://www.infinitepay.io/)
- [InfinitePay checkout documentation](https://www.infinitepay.io/checkout-documentacao)
- [InfinitePay integration guide (blog)](https://www.infinitepay.io/blog/integracao-infinitepay)
- [InfinitePay help: how to use the integrated checkout](https://ajuda.infinitepay.io/pt-BR/articles/10766888-como-usar-o-checkout-integrado-da-infinitepay)
- [InfinitePay help: Gestão de Cobranças](https://ajuda.infinitepay.io/pt-BR/articles/7263087-como-funciona-a-gestao-de-cobrancas)
- [Mercado Pago: checkout and fees](https://www.mercadopago.com.br/ferramentas-para-vender/check-out)
- [Mercado Pago: Checkout Transparente explained](https://www.mercadopago.com.br/blog/checkout-transparente-mp-evite-mudanca-pagina)
- [Mercado Pago Developers: Checkout API overview](https://www.mercadopago.com.br/developers/pt/docs/checkout-api-orders/overview)
- [AbacatePay: Mercado Pago fees compared across their pages](https://www.abacatepay.com/blog/taxas-do-mercado-pago)
- [Dardo Studio: payment gateways in Brazil, 9 options](https://dardo.studio/pt/blog/gateway-de-pagamento/)
- [Mind Consulting: best payment APIs in Brazil 2026](https://mindconsulting.com.br/2026/11/melhores-apis-pagamento-brasil-comparativo/)
- [Pagar.me offers](https://www.pagar.me/ofertas)
