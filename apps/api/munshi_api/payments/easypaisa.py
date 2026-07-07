"""EasypaisaProvider — Easypay integration stub per V5 findings [VERIFY].

DISABLED unless FEATURE_EASYPAISA=true. Field names follow the documented
Easypay REST shape at plan date; re-verify before enabling."""

import base64

import httpx

from munshi_api.payments.base import DepositInstructions, DepositRequest, PaymentProvider
from munshi_shared import get_settings


class EasypaisaProvider(PaymentProvider):
    name = "easypaisa"

    async def request_deposit(self, req: DepositRequest) -> DepositInstructions:
        s = get_settings()
        if not s.feature_easypaisa:
            raise RuntimeError("Easypaisa disabled — flip FEATURE_EASYPAISA after V5 verification")
        credentials = base64.b64encode(
            f"{s.easypaisa_store_id}:{s.easypaisa_account_num}".encode()
        ).decode()
        payload = {
            "orderId": req.booking_id[:20],
            "storeId": s.easypaisa_store_id,
            "transactionAmount": f"{req.amount_paisa / 100:.2f}",
            "transactionType": "MA",
            "mobileAccountNo": req.customer_phone.removeprefix("+92"),
            "emailAddress": "",
        }
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.post(
                f"{s.easypaisa_base_url}/easypay-service/rest/v4/initiate-ma-transaction",
                json=payload,
                headers={"Credentials": credentials},
            )
        data = resp.json()
        return DepositInstructions(
            provider=self.name,
            payment_url=data.get("paymentTokenUrl"),
            manual_account=None,
            reference=data.get("transactionId", req.booking_id[:8]),
        )

    async def verify(self, booking_id: str, txn_ref: str) -> bool:
        s = get_settings()
        if not s.feature_easypaisa:
            return False
        credentials = base64.b64encode(
            f"{s.easypaisa_store_id}:{s.easypaisa_account_num}".encode()
        ).decode()
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(
                f"{s.easypaisa_base_url}/easypay-service/rest/v4/inquire-transaction",
                params={"orderId": booking_id[:20], "storeId": s.easypaisa_store_id},
                headers={"Credentials": credentials},
            )
        data = resp.json()
        return data.get("transactionStatus") in ("PAID", "SUCCESS")
