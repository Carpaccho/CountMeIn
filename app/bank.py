from app.models import BankOperation, MerchantTransfer, ParticipantShare, PaymentSession


class BankSimulator:
    """Create local operations in the caller's transaction."""

    def request(self, share: ParticipantShare, payment_details: str) -> None:
        share.operation = BankOperation(payment_details=payment_details, amount=share.amount)

    def pay_merchant(self, payment: PaymentSession) -> MerchantTransfer:
        return MerchantTransfer(
            payment_id=payment.id, merchant_details=payment.merchant_details,
            amount=payment.total_amount, currency=payment.currency,
        )
