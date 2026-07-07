"""JazzCashProvider — sandbox integration per V5 findings [VERIFY].

DISABLED unless FEATURE_JAZZCASH=true. Request/response field names follow
JazzCash's documented v1.1 REST 'Payment via Link/MWallet' shape at plan date;
re-verify against live merchant docs before enabling in production."""

import hashlib
import hmac
from datetime import timedelta

import httpx

from munshi_api.payments.base import DepositInstructions, DepositRequest, PaymentProvider
from munshi_shared import get_settings
from munshi_shared.timeutil import to_karachi, utcnow


class JazzCashProvider(PaymentProvider):
    name = "jazzcash"

    def _secure_hash(self, fields: dict[str, str]) -> str:
        s = get_settings()
        msg = "&".join(v for _, v in sorted(fields.items()) if v)
        return hmac.new(
            s.jazzcash_integrity_salt.encode(), msg.encode(), hashlib.sha256
        ).hexdigest().upper()

    async def request_deposit(self, req: DepositRequest) -> DepositInstructions:
        s = get_settings()
        if not s.feature_jazzcash:
            raise RuntimeError("JazzCash disabled — flip FEATURE_JAZZCASH after V5 verification")
        now = to_karachi(utcnow())
        txn_ref = f"T{now:%Y%m%d%H%M%S}{req.booking_id[:4]}"
        fields = {
            "pp_MerchantID": s.jazzcash_merchant_id,
            "pp_Password": s.jazzcash_password,
            "pp_TxnRefNo": txn_ref,
            "pp_Amount": str(req.amount_paisa),  # JazzCash expects paisa
            "pp_TxnCurrency": "PKR",
            "pp_TxnDateTime": now.strftime("%Y%m%d%H%M%S"),
            "pp_TxnExpiryDateTime": (now + timedelta(hours=2)).strftime("%Y%m%d%H%M%S"),
            "pp_BillReference": req.booking_id[:20],
            "pp_Description": "Booking deposit",
        }
        fields["pp_SecureHash"] = self._secure_hash(fields)
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post(
                f"{s.jazzcash_base_url}/ApplicationAPI/API/Payment/DoTransaction",
                json=fields,
            )
        data = resp.json()
        return DepositInstructions(
            provider=self.name,
            payment_url=data.get("pp_PaymentURL"),
            manual_account=None,
            reference=txn_ref,
        )

    async def verify(self, booking_id: str, txn_ref: str) -> bool:
        s = get_settings()
        if not s.feature_jazzcash:
            return False
        fields = {
            "pp_MerchantID": s.jazzcash_merchant_id,
            "pp_Password": s.jazzcash_password,
            "pp_TxnRefNo": txn_ref,
        }
        fields["pp_SecureHash"] = self._secure_hash(fields)
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post(
                f"{s.jazzcash_base_url}/ApplicationAPI/API/PaymentInquiry/Inquire",
                json=fields,
            )
        data = resp.json()
        return data.get("pp_ResponseCode") in ("000", "121")
