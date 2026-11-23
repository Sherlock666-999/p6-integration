from pathlib import Path

import pytest
from django.core.exceptions import ImproperlyConfigured

from config.database_tls import build_mysql_tls_options


def test_development_without_tls_keeps_local_defaults():
    assert build_mysql_tls_options({}, debug=True) == {}


def test_ca_defaults_to_identity_verification(tmp_path):
    ca = tmp_path / "test-ca.pem"
    ca.write_text("test-only certificate placeholder", encoding="ascii")

    assert build_mysql_tls_options({"MYSQL_SSL_CA": str(ca)}, debug=True) == {
        "ssl": {"ca": str(ca)},
        "ssl_mode": "VERIFY_IDENTITY",
    }
    assert build_mysql_tls_options({"MYSQL_SSL_CA": str(ca)}, debug=False) == {
        "ssl": {"ca": str(ca)},
        "ssl_mode": "VERIFY_IDENTITY",
    }


def test_development_can_keep_explicit_ca_only_mode(tmp_path):
    ca = tmp_path / "test-ca.pem"
    ca.write_text("test-only certificate placeholder", encoding="ascii")

    assert build_mysql_tls_options(
        {"MYSQL_SSL_CA": str(ca), "MYSQL_SSL_MODE": "verify_ca"}, debug=True
    ) == {"ssl": {"ca": str(ca)}, "ssl_mode": "VERIFY_CA"}


def test_production_rejects_missing_ca():
    with pytest.raises(ImproperlyConfigured, match="MYSQL_SSL_CA is required"):
        build_mysql_tls_options({}, debug=False)


def test_configured_mode_requires_ca():
    with pytest.raises(ImproperlyConfigured, match="MYSQL_SSL_CA is required"):
        build_mysql_tls_options({"MYSQL_SSL_MODE": "VERIFY_IDENTITY"}, debug=True)


@pytest.mark.parametrize("mode", ["VERIFY_CA", "REQUIRED", "PREFERRED", "DISABLED", "UNKNOWN"])
def test_production_rejects_every_mode_except_identity(tmp_path, mode):
    ca = tmp_path / "test-ca.pem"
    ca.write_text("test-only certificate placeholder", encoding="ascii")

    with pytest.raises(ImproperlyConfigured, match="MYSQL_SSL_MODE must be VERIFY_IDENTITY"):
        build_mysql_tls_options({"MYSQL_SSL_CA": str(ca), "MYSQL_SSL_MODE": mode}, debug=False)


def test_unreadable_or_missing_ca_is_rejected():
    with pytest.raises(ImproperlyConfigured, match="readable CA certificate"):
        build_mysql_tls_options({"MYSQL_SSL_CA": "missing-ca.pem"}, debug=False)


def test_development_rejects_nonverifying_tls_modes(tmp_path):
    ca = tmp_path / "test-ca.pem"
    ca.write_text("test-only certificate placeholder", encoding="ascii")

    with pytest.raises(ImproperlyConfigured, match="VERIFY_IDENTITY or VERIFY_CA"):
        build_mysql_tls_options({"MYSQL_SSL_CA": str(ca), "MYSQL_SSL_MODE": "DISABLED"}, debug=True)


def test_production_example_keeps_public_intraday_and_history_disabled():
    project_root = Path(__file__).resolve().parents[1]
    lines = set((project_root / ".env.production.example").read_text(encoding="utf-8").splitlines())

    assert "MYSQL_SSL_MODE=VERIFY_IDENTITY" in lines
    assert "MARKET_DATA_AUTO_REFRESH=1" in lines
    assert "INTRADAY_QUOTE_MODE=disabled" in lines
    assert "INTRADAY_PUBLIC_REALTIME_AUTHORIZED=0" in lines
    assert "HISTORICAL_PUBLIC_DATA_AUTHORIZED=0" in lines
