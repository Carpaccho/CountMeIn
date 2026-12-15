from app.models import BankOperation, ParticipantShare


class BankSimulator:
    """Create local operations in the caller's transaction."""

    def request(self, share: ParticipantShare, payment_details: str) -> None:
        share.operation = BankOperation(payment_details=payment_details, amount=share.amount)
