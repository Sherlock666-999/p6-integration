"""Fail-closed checks for disposable Django test database settings."""


def _database_name(value):
    return value.strip() if isinstance(value, str) else ""


def validate_disposable_test_database(database_settings, allow_drop):
    """Validate effective NAME/TEST.NAME before Django can create or drop a DB."""
    if str(allow_drop).strip().upper() != "YES":
        raise ValueError("MYSQL_TEST_ALLOW_DROP must be explicitly set to YES.")

    if not isinstance(database_settings, dict):
        raise ValueError("The default database settings are invalid.")

    application_name = _database_name(database_settings.get("NAME"))
    test_settings = database_settings.get("TEST")
    test_name = _database_name(test_settings.get("NAME")) if isinstance(test_settings, dict) else ""

    if not application_name:
        raise ValueError("The effective application database NAME must be configured.")
    if not test_name or not test_name.casefold().startswith("test_"):
        raise ValueError("The effective test database TEST.NAME must begin with test_.")
    if application_name.casefold() == test_name.casefold():
        raise ValueError("The application database NAME and test database TEST.NAME must differ.")

    return test_name
