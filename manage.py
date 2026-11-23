# 主程式
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=False)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

if sys.argv[1:2] == ["test"]:
    from django.conf import settings

    from config.test_database_guard import validate_disposable_test_database

    try:
        validate_disposable_test_database(
            settings.DATABASES["default"], os.environ.get("MYSQL_TEST_ALLOW_DROP", "")
        )
    except ValueError as exc:
        raise SystemExit(f"Refusing to run Django tests: {exc}") from None

from django.core.management import execute_from_command_line

execute_from_command_line(sys.argv)
