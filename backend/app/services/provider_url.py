"""Allow autofill only on supported application hosts."""

from urllib.parse import urlsplit


def application_provider(url: str) -> str | None:
    try:
        parsed = urlsplit(url)
        host = parsed.hostname or ""
        if (
            parsed.scheme != "https"
            or parsed.username is not None
            or parsed.port not in (None, 443)
        ):
            return None
    except ValueError:
        return None
    for domain, provider in [("greenhouse.io", "greenhouse"), ("lever.co", "lever")]:
        if host == domain or host.endswith("." + domain):
            return provider
    return None
