"""PaymentProvider adapter (F10). The product must work on day 1 for any
business without merchant onboarding → ManualProvider is the default.
JazzCash/Easypaisa are behind feature flags until V5 verification passes."""

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class DepositRequest:
    booking_id: str
    business_id: str
    customer_phone: str
    amount_paisa: int


@dataclass
class DepositInstructions:
    provider: str
    # Either a hosted payment link…
    payment_url: str | None
    # …or manual instructions (account number to send to + "reply with TRX ID")
    manual_account: str | None
    reference: str


class PaymentProvider(ABC):
    name: str

    @abstractmethod
    async def request_deposit(self, req: DepositRequest) -> DepositInstructions: ...

    @abstractmethod
    async def verify(self, booking_id: str, txn_ref: str) -> bool:
        """True if the deposit is verified. ManualProvider returns False here —
        verification happens when the owner taps ✅ in WhatsApp."""
