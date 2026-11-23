"""Exercise MySQL TLS identity checks against the exact application image."""

import importlib.metadata
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys

import MySQLdb
import django
from django.conf import settings
from django.db import connections


def report_runtime() -> None:
    extension = Path(MySQLdb._mysql.__file__).resolve()
    ldd = subprocess.run(["ldd", str(extension)], check=True, capture_output=True, text=True)
    links = [
        line.strip()
        for line in ldd.stdout.splitlines()
        if any(name in line.lower() for name in ("mariadb", "mysqlclient", "libssl", "libcrypto", "gnutls"))
    ]
    if not any(re.search(r"libmariadb\.so\.3\b", line) for line in links):
        raise AssertionError(f"Expected the Docker runtime's libmariadb.so.3; linked libraries: {links!r}")
    print(json.dumps({
        "python": sys.version.split()[0],
        "mysqlclient": importlib.metadata.version("mysqlclient"),
        "client_info": MySQLdb.get_client_info(),
        "extension": str(extension),
        "linked_tls_and_mysql_libraries": links,
    }, sort_keys=True))


def connection_arguments(host: str) -> dict[str, object]:
    database = settings.DATABASES["default"]
    return {
        "host": host,
        "port": int(database["PORT"]),
        "user": database["USER"],
        "passwd": database["PASSWORD"],
        "db": database["NAME"],
        "connect_timeout": 5,
    }


def expect_mysql_rejection(label: str, **options: object) -> None:
    expected_codes = {
        "wrong CA": (2026, "TLS certificate verification rejection"),
        "wrong hostname": (2026, "TLS hostname verification rejection"),
        "TLS disabled against require_secure_transport": (
            3159,
            "server require_secure_transport rejection",
        ),
    }
    expected_code, classification = expected_codes[label]
    try:
        connection = MySQLdb.connect(**options)
    except MySQLdb.Error as exc:
        error_code = exc.args[0] if exc.args and isinstance(exc.args[0], int) else None
        if error_code != expected_code:
            raise AssertionError(
                f"{label} expected MySQL error {expected_code}; received code {error_code!r}"
            ) from None
        print(f"PASS {label}: MySQL error {error_code} ({classification})")
        return
    connection.close()
    raise AssertionError(f"{label} unexpectedly connected")


def assert_valid_identity_connection() -> None:
    connection = connections["default"]
    connection.close()
    with connection.cursor() as cursor:
        cursor.execute("SHOW SESSION STATUS LIKE 'Ssl_cipher'")
        cipher_row = cursor.fetchone()
        cursor.execute("SELECT @@GLOBAL.require_secure_transport")
        secure_transport = cursor.fetchone()
    assert cipher_row and cipher_row[1], f"Expected an encrypted session, got {cipher_row!r}"
    assert secure_transport and secure_transport[0] in (1, True), (
        f"Expected require_secure_transport=ON, got {secure_transport!r}"
    )
    print(f"PASS valid CA + hostname: encrypted session ({cipher_row[1]})")
    connection.close()


def main() -> None:
    django.setup()
    report_runtime()
    assert settings.DEBUG is False, "TLS probe must use production settings"
    assert settings.DATABASES["default"]["OPTIONS"]["ssl_mode"] == "VERIFY_IDENTITY"
    assert settings.MARKET_DATA_AUTO_REFRESH is True
    assert settings.INTRADAY_QUOTE_MODE == "disabled"
    assert settings.FUGLE_API_KEY == ""
    assert settings.INTRADAY_PUBLIC_REALTIME_AUTHORIZED is False
    assert settings.HISTORICAL_PUBLIC_DATA_AUTHORIZED is False

    assert_valid_identity_connection()

    args = connection_arguments(settings.DATABASES["default"]["HOST"])
    wrong_ca = os.environ["MYSQL_TEST_WRONG_CA"]
    expect_mysql_rejection(
        "wrong CA",
        **args,
        ssl={"ca": wrong_ca},
        ssl_mode="VERIFY_IDENTITY",
    )
    assert_valid_identity_connection()

    right_host = settings.DATABASES["default"]["HOST"]
    wrong_host = os.environ["MYSQL_TEST_WRONG_HOST"]
    right_ip = socket.gethostbyname(right_host)
    wrong_ip = socket.gethostbyname(wrong_host)
    assert right_ip == wrong_ip, f"wrong-host alias must resolve to the same DB ({right_ip} != {wrong_ip})"
    expect_mysql_rejection(
        "wrong hostname",
        **connection_arguments(wrong_host),
        ssl={"ca": settings.DATABASES["default"]["OPTIONS"]["ssl"]["ca"]},
        ssl_mode="VERIFY_IDENTITY",
    )
    assert_valid_identity_connection()

    expect_mysql_rejection(
        "TLS disabled against require_secure_transport",
        **args,
        ssl_mode="DISABLED",
    )
    assert_valid_identity_connection()
    print("TLS identity probe passed all four scenarios")


if __name__ == "__main__":
    # 主程式
    main()
