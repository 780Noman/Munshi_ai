"""ManualProvider: customer sends money person-to-person (JazzCash/Easypaisa/
bank) and replies with the TRX ID (or a screenshot). The owner gets a ✅ verify
button in their WhatsApp thread. Ships day 1 (D2 fallback)."""

from munshi_api import db
from munshi_api.payments.base import DepositInstructions, DepositRequest, PaymentProvider


class ManualProvider(PaymentProvider):
    name = "manual"

    async def request_deposit(self, req: DepositRequest) -> DepositInstructions:
        biz = await db.fetchrow(
            "select wa_display_number from businesses where id = $1", req.business_id
        )
        await db.execute(
            """update bookings set deposit_state = 'requested'
               where id = $1 and business_id = $2""",
            req.booking_id, req.business_id,
        )
        return DepositInstructions(
            provider=self.name,
            payment_url=None,
            manual_account=biz["wa_display_number"] if biz else None,
            reference=req.booking_id[:8],
        )

    async def claim(self, business_id: str, booking_id: str, txn_ref: str) -> None:
        """Customer replied with a TRX ID → mark claimed, owner verifies."""
        await db.execute(
            """update bookings set deposit_state = 'claimed', deposit_txn_ref = $3
               where id = $1 and business_id = $2 and deposit_state in ('requested','none')""",
            booking_id, business_id, txn_ref,
        )

    async def verify(self, booking_id: str, txn_ref: str) -> bool:
        # Manual verification is a human action (owner ✅ tap), never automatic.
        return False
