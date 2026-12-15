from decimal import Decimal
from uuid import UUID

import pytest
from sqlalchemy import Column, MetaData, Table, select

from app.models import MONEY
from app.payments import MAX_AMOUNT, PaymentQR, Share, money, parse_qr, split_shares

QR = "countmein://pay?merchant=cafe-demo&amount=1200.00&currency=RUB&ref=order-1001"
OWNER, FIRST, LAST, OTHER = (UUID(int=i) for i in range(1, 5))


def test_qr():
    assert parse_qr(QR) == PaymentQR("cafe-demo", Decimal("1200.00"), "RUB", "order-1001")
    assert parse_qr(QR.replace("cafe-demo", "Cafe%20A%26B")).merchant == "Cafe A&B"


@pytest.mark.parametrize("payload", [
    "", QR.replace("pay?", "pay/?"), QR.replace("countmein", "https"),
    QR.replace("merchant=cafe-demo&", ""), QR.replace("amount=1200.00&", ""),
    QR.replace("currency=RUB&", ""), QR.split("&ref")[0], QR.replace("RUB", "USD"),
    QR + "&ref=other", QR + "&amount=1", QR + "&extra=1", QR + "#fragment",
    QR.replace("cafe-demo", "%20"), QR.replace("order-1001", ""),
    QR + "%00", QR + "%FF", QR + "%2Z", QR + "\n",
])
def test_bad_qr(payload):
    with pytest.raises(ValueError):
        parse_qr(payload)


@pytest.mark.parametrize("amount", [
    "0", "-1", "1.001", "1.000", "1,20", "1e2", "NaN", "Infinity", "10000000000000000",
])
def test_bad_qr_amount(amount):
    with pytest.raises(ValueError):
        parse_qr(QR.replace("1200.00", amount))


@pytest.mark.parametrize("amount", [1.25, Decimal("NaN"), Decimal("Infinity"), Decimal("1.001")])
def test_invalid_money(amount):
    with pytest.raises(ValueError):
        money(amount)


def test_equal_split():
    assert split_shares(Decimal("100"), OWNER, [FIRST, LAST]) == [
        Share(OWNER, Decimal("33.33")), Share(FIRST, Decimal("33.33")),
        Share(LAST, Decimal("33.34")),
    ]
    assert split_shares(MAX_AMOUNT, OWNER, []) == [Share(OWNER, MAX_AMOUNT)]
    for cents in range(3, 104):
        total = Decimal(cents) / 100
        amounts = [s.amount for s in split_shares(total, OWNER, [FIRST, LAST])]
        assert sum(amounts) == total
        assert amounts[0] == amounts[1] > 0
        assert amounts[-1] >= amounts[0]


@pytest.mark.parametrize("friends", [[FIRST, FIRST], [OWNER]])
def test_duplicate_participants(friends):
    with pytest.raises(ValueError):
        split_shares(Decimal("100"), OWNER, friends)


def test_insufficient_funds():
    with pytest.raises(ValueError):
        split_shares(Decimal("0.02"), OWNER, [FIRST, LAST])


def test_explicit_order():
    shares = [Share(FIRST, Decimal("0.20")), Share(OWNER, Decimal("0.10"))]
    assert split_shares(Decimal("0.30"), OWNER, [FIRST], shares) == shares[::-1]


@pytest.mark.parametrize("pairs", [
    [], [(OWNER, "1")], [(OWNER, ".5"), (OTHER, ".5")],
    [(OWNER, ".5"), (FIRST, ".5"), (FIRST, ".5")],
    [(OWNER, "1"), (FIRST, "0")], [(OWNER, "2"), (FIRST, "-1")],
    [(OWNER, ".5"), (FIRST, ".49")], [(OWNER, ".5"), (FIRST, ".51")],
    [(OWNER, ".505"), (FIRST, ".495")],
])
def test_invalid_explicit(pairs):
    with pytest.raises(ValueError):
        split_shares(Decimal("1"), OWNER, [FIRST], [Share(i, Decimal(v)) for i, v in pairs])


def test_postgres_money(postgres):
    table = Table("money_probe", MetaData(), Column("amount", MONEY), prefixes=["TEMPORARY"])
    with postgres.connect() as conn:
        table.create(conn)
        values = [Decimal("0.01"), Decimal("33.34"), MAX_AMOUNT]
        conn.execute(table.insert(), [{"amount": v} for v in values])
        stored = conn.scalars(select(table.c.amount).order_by(table.c.amount)).all()
        assert stored == values
        assert all(isinstance(v, Decimal) and v.as_tuple().exponent == -2 for v in stored)
