from app.providers.smtp import SMTPProvider
from app.providers.webpush import WebPushProvider

_PROVIDERS = {provider.key: provider() for provider in (SMTPProvider, WebPushProvider)}


def get_provider(key: str):
    try:
        return _PROVIDERS[key.strip().lower()]
    except (KeyError, AttributeError) as exc:
        raise KeyError(f"Unsupported provider: {key}") from exc


def list_providers():
    return list(_PROVIDERS.values())
