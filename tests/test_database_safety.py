import importlib.util
from copy import deepcopy
from pathlib import Path
import runpy
import sys
from unittest.mock import patch

import pytest
from config.test_database_guard import validate_disposable_test_database
from django.conf import settings
from django.db import connection


def _database_settings(application_name, test_name):
    return {"NAME": application_name, "TEST": {"NAME": test_name}}


def test_disposable_test_database_requires_explicit_allow_and_test_prefix():
    with pytest.raises(ValueError, match="explicitly set to YES"):
        validate_disposable_test_database(_database_settings("stock_site", "test_tmp"), "")
    with pytest.raises(ValueError, match="begin with test_"):
        validate_disposable_test_database(_database_settings("stock_site", "temporary"), "YES")


def test_disposable_test_database_rejects_trimmed_case_insensitive_same_name():
    with pytest.raises(ValueError, match="must differ"):
        validate_disposable_test_database(
            _database_settings(" test_protected_app ", "TEST_PROTECTED_APP"), "YES"
        )


def test_disposable_test_database_accepts_distinct_effective_names():
    assert validate_disposable_test_database(
        _database_settings(" stock_site ", "test_stock_site_disposable "), " yes "
    ) == "test_stock_site_disposable"


def test_manage_test_rejects_same_database_before_runner_or_connection(monkeypatch):
    same_name = "test_protected_app"
    databases = deepcopy(settings.DATABASES)
    databases["default"]["NAME"] = same_name
    databases["default"].setdefault("TEST", {})["NAME"] = same_name
    project_root = Path(__file__).resolve().parents[1]
    configured_database = settings.DATABASES["default"]
    monkeypatch.setitem(configured_database, "NAME", same_name)
    monkeypatch.setitem(configured_database, "TEST", databases["default"]["TEST"])
    monkeypatch.setitem(connection.settings_dict, "NAME", same_name)
    monkeypatch.setitem(connection.settings_dict, "TEST", databases["default"]["TEST"])
    monkeypatch.setenv("MYSQL_DATABASE", same_name)
    monkeypatch.setenv("MYSQL_TEST_DATABASE", same_name)
    monkeypatch.setenv("MYSQL_TEST_ALLOW_DROP", "YES")

    with patch.object(sys, "argv", ["manage.py", "test"]):
        with patch("django.core.management.execute_from_command_line") as runner:
            with patch.object(connection, "ensure_connection") as connect:
                with patch.object(connection, "cursor") as cursor:
                    with pytest.raises(SystemExit, match="must differ"):
                        runpy.run_path(str(project_root / "manage.py"), run_name="__main__")
            runner.assert_not_called()
            connect.assert_not_called()
            cursor.assert_not_called()


def test_pytest_fixture_rejects_same_database_before_db_or_setup(monkeypatch):
    from_name = "test_protected_app"
    database_config = deepcopy(connection.settings_dict)
    database_config["NAME"] = from_name
    database_config.setdefault("TEST", {})["NAME"] = from_name
    monkeypatch.setattr(connection, "settings_dict", database_config)
    monkeypatch.setenv("RUN_MYSQL_INTEGRATION", "YES")
    monkeypatch.setenv("MYSQL_DATABASE", from_name)
    monkeypatch.setenv("MYSQL_TEST_DATABASE", from_name)
    monkeypatch.setenv("MYSQL_TEST_ALLOW_DROP", "YES")

    module_path = Path(__file__).with_name("test_mysql_integration.py")
    spec = importlib.util.spec_from_file_location("p2_test_mysql_integration_safety", module_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    fixture = module.project_database.__wrapped__()
    with patch.object(connection, "close") as close:
        with patch.object(connection, "ensure_connection") as connect:
            with patch.object(connection, "cursor") as cursor:
                with patch.object(module, "setup_databases") as setup:
                    with pytest.raises(BaseException, match="must differ"):
                        next(fixture)
    close.assert_not_called()
    connect.assert_not_called()
    cursor.assert_not_called()
    setup.assert_not_called()
    fixture.close()
