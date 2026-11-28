"""Strict MySQL TLS options shared by the Django settings and isolated tests."""

from collections.abc import Mapping
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured


def build_mysql_tls_options(environ: Mapping[str, str], *, debug: bool) -> dict[str, object]:
    ca_value = environ.get("MYSQL_SSL_CA", "").strip()
    default_mode = "VERIFY_IDENTITY" if ca_value else ""
    mode = (environ.get("MYSQL_SSL_MODE") or default_mode).strip().upper()

    if not ca_value:
        if mode:
            raise ImproperlyConfigured("MYSQL_SSL_CA is required when MYSQL_SSL_MODE is configured.")
        if not debug:
            raise ImproperlyConfigured("MYSQL_SSL_CA is required outside development mode.")
        return {}

    ca_path = Path(ca_value)
    if not ca_path.is_file() or not os.access(ca_path, os.R_OK):
        raise ImproperlyConfigured("MYSQL_SSL_CA must point to a readable CA certificate file.")

    if mode == "VERIFY_IDENTITY":
        return {"ssl": {"ca": ca_value}, "ssl_mode": mode}
    if debug and mode == "VERIFY_CA":
        return {"ssl": {"ca": ca_value}, "ssl_mode": mode}
    if debug:
        raise ImproperlyConfigured("MYSQL_SSL_MODE must be VERIFY_IDENTITY or VERIFY_CA in development mode.")
    raise ImproperlyConfigured("MYSQL_SSL_MODE must be VERIFY_IDENTITY for production database connections.")
                                                            