from munshi_api.payments.base import PaymentProvider
from munshi_api.payments.easypaisa import EasypaisaProvider
from munshi_api.payments.jazzcash import JazzCashProvider
from munshi_api.payments.manual import ManualProvider
from munshi_shared import get_settings

_PROVIDERS: dict[str, PaymentProvider] = {
    "manual": ManualProvider(),
    "jazzcash": JazzCashProvider(),
    "easypaisa": EasypaisaProvider(),
}


def get_provider(name: str | None = None) -> PaymentProvider:
    s = get_settings()
    chosen = name or s.payments_default_provider
    if chosen == "jazzcash" and not s.feature_jazzcash:
        chosen = "manual"
    if chosen == "easypaisa" and not s.feature_easypaisa:
        chosen = "manual"
    return _PROVIDERS[chosen]


def manual_provider() -> ManualProvider:
    provider = _PROVIDERS["manual"]
    assert isinstance(provider, ManualProvider)
    return provider
