from datetime import date
from ssl import CERT_REQUIRED
from urllib.error import HTTPError
from urllib.request import HTTPSHandler, Request

import pytest

from market.providers.fugle_http import RejectRedirectHandler, _FUGLE_OPENER, fugle_urlopen
from market.providers.historical import FugleHistoricalProvider
from market.providers.intraday import FugleRestProvider, IntradayProviderError


def test_default_fugle_transport_keeps_tls_verification_and_rejects_redirects():
    handler = RejectRedirectHandler()
    original = Request("https://api.fugle.tw/request", headers={"X-API-KEY": "key"})
    redirected = handler.redirect_request(
        original, None, 302, "Found", {}, "https://example.invalid/steal-key",
    )
    https_handler = next(item for item in _FUGLE_OPENER.handlers if isinstance(item, HTTPSHandler))

    assert redirected is None
    assert https_handler._context.check_hostname is True
    assert https_handler._context.verify_mode == CERT_REQUIRED
    assert FugleRestProvider("key").opener is fugle_urlopen
    assert FugleHistoricalProvider("key").opener is fugle_urlopen


@pytest.mark.parametrize("api", ["quote", "history"])
def test_fugle_provider_does_not_retry_or_forward_key_after_redirect(api):
    requests = []

    def redirect_once(request, timeout):
        requests.append(request)
        raise HTTPError(
            request.full_url, 302, "redirect", {"Location": "https://example.invalid/"}, None,
        )

    if api == "quote":
        provider = FugleRestProvider("private-test-key", opener=redirect_once)
        fetch = lambda: provider.fetch_quote("2330")
        official_url = provider.base_url + "2330"
    else:
        provider = FugleHistoricalProvider("private-test-key", opener=redirect_once)
        fetch = lambda: provider.fetch_daily_candles(
            "2330", date(2026, 10, 1), date(2026, 10, 2),
        )
        official_url = provider.base_url + "2330?"

    with pytest.raises(IntradayProviderError, match="UPSTREAM_HTTP_ERROR"):
        fetch()

    assert len(requests) == 1
    assert requests[0].full_url.startswith(official_url)
    assert requests[0].get_header("X-api-key") == "private-test-key"
    assert "private-test-key" not in requests[0].full_url
