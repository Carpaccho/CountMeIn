"""Parse simulated payments and calculate ordered shares without database access."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from urllib.parse import parse_qsl
from uuid import UUID

MONEY_PRECISION = 18
MONEY_SCALE = 2
CENT = Decimal("0.01")
MAX_AMOUNT = Decimal("9999999999999999.99")
QR_PREFIX = "countmein://pay?"


@dataclass(frozen=True)
class PaymentQR:
    merchant: str
    amount: Decimal
    currency: str
    payment_reference: str


@dataclass(frozen=True)
class Share:
    participant_id: UUID
    amount: Decimal


def money(value: Decimal | str) -> Decimal:
    """Reject fractional kopecks, non-finite numbers and binary floats."""
    if isinstance(value, str):
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", value):
            raise ValueError("Invalid money format")
        value = Decimal(value)
    if not isinstance(value, Decimal) or not value.is_finite() or not CENT <= value <= MAX_AMOUNT:
        raise ValueError("Amount outside the supported range")
    normalized = value.quantize(CENT)
    if normalized != value:
        raise ValueError("Fractional kopecks are not supported")
    return normalized


def parse_qr(payload: str) -> PaymentQR:
    if not isinstance(payload, str) or not payload.startswith(QR_PREFIX):
        raise ValueError("Expected countmein://pay URI")
    query = payload[len(QR_PREFIX):]
    if not query.isprintable() or re.search(r"[\s#]|%(?![0-9a-fA-F]{2})", query):
        raise ValueError("Invalid QR encoding")
    pairs = parse_qsl(query, keep_blank_values=True, strict_parsing=True,
                      errors="strict", max_num_fields=4)
    fields = dict(pairs)
    if len(fields) != len(pairs) or fields.keys() != {"merchant", "amount", "currency", "ref"}:
        raise ValueError("Expected merchant, amount, currency and ref exactly once")
    if any(not v.strip() or v != v.strip() or not v.isprintable() for v in fields.values()):
        raise ValueError("Invalid QR field")
    if fields["currency"] != "RUB":
        raise ValueError("Only RUB is supported")
    return PaymentQR(fields["merchant"], money(fields["amount"]), fields["currency"], fields["ref"])


def split_shares(
    total: Decimal,
    creator_id: UUID,
    friend_ids: Sequence[UUID],
    explicit: Sequence[Share] | None = None,
) -> list[Share]:
    """Return creator first, then friends in selection order."""
    total = money(total)
    participants = [creator_id, *friend_ids]
    if not all(isinstance(item, UUID) for item in participants):
        raise ValueError("Participant IDs must be UUIDs")
    if len(set(participants)) != len(participants):
        raise ValueError("Duplicate participant")

    if explicit is None:
        # Divide whole kopecks so the last share always stays positive.
        base, remainder = divmod(int(total * 100), len(participants))
        if not base:
            raise ValueError("Every participant needs at least one kopeck")
        amounts = [CENT * base] * len(participants)
        amounts[-1] += CENT * remainder
    else:
        by_id = {share.participant_id: money(share.amount) for share in explicit}
        if len(by_id) != len(explicit) or by_id.keys() != set(participants):
            raise ValueError("Expected exactly one share per participant")
        amounts = [by_id[item] for item in participants]
        if sum(amounts) != total:
            raise ValueError("Shares must add up to the total")

    return [Share(item, amount) for item, amount in zip(participants, amounts, strict=True)]
