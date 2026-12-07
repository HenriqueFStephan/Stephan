"""Provisional price of one invitation list.

R$ 10 per form is a placeholder. It is not the published price.
The charge records the count and the method the company picked.
It does not debit, and it does not know a recipient account.
"""

from __future__ import annotations

UNIT_CENTS = 1_000

# Instruments a Brazilian service company can offer on a remote charge.
# The card number stays at the payment institution. A payment link is the
# institution's page, where the payer picks Pix, boleto, or card.
METHODS = (
    "pix",
    "pix_automatic",
    "boleto",
    "credit",
    "credit_installments",
    "debit",
    "payment_link",
    "ted",
)


class UnknownPaymentMethod(Exception):
    """The company picked a method that is not in the catalog."""

    def __init__(self, method: str) -> None:
        self.method = method
        super().__init__(method)


class PaymentRequired(Exception):
    """No longer raised when a list is saved. Kept so older imports keep working."""


class SkipNotAllowed(Exception):
    """A company cannot release its own list without a method, unless it is internal."""


def require_method(method: str) -> str:
    code = method.strip()
    if code not in METHODS:
        raise UnknownPaymentMethod(code)
    return code


def gate_payment(
    slug: str, method: str, skip: bool, forms: int, *, allow_skip: bool = False
) -> str | None:
    """Return the method stored with the list, or None when there is none.

    The internal company may skip its own list. The internal login may also skip
    when it places a list on another company (``allow_skip``). That records no debit.

    A list can be saved without a method. Saving only stores the people: it is the first
    step. The charge stays "quoted" and no step can go out until the list is paid, which
    campaign_store.plan_step checks. A method that is sent must still be a known one.
    """
    if skip:
        if slug != "internal" and not allow_skip:
            raise SkipNotAllowed()
        return None
    if forms <= 0:
        return None
    code = method.strip()
    if not code:
        return None
    return require_method(code)


def quote_forms(forms: int, method: str | None = None) -> dict:
    count = forms if forms > 0 else 0
    return {
        "forms": count,
        "unit_cents": UNIT_CENTS,
        "total_cents": count * UNIT_CENTS,
        "provisional": True,
        "methods": list(METHODS),
        "method": method,
        "charged": False,
    }
