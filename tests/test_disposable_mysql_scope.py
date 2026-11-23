"""No database needed to prove the temporary integration SQL boundary."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from config.disposable_mysql_scope import DisposableMySQLScope

SCHEMA='test_v3_audit_abcdef123456'


def invoke(scope,sql,database=None,execute=None):
    executor=execute or Mock(return_value='executed')
    return scope(executor,sql,(),False,{'connection':SimpleNamespace(settings_dict={'NAME':database})})


def test_only_successfully_created_schema_can_be_written_and_dropped():
    scope=DisposableMySQLScope(SCHEMA)
    with pytest.raises(ValueError):invoke(scope,'DROP DATABASE `'+SCHEMA+'`')
    with pytest.raises(ValueError):invoke(scope,'INSERT INTO market_instrument VALUES (%s)',SCHEMA)
    assert invoke(scope,'CREATE DATABASE `'+SCHEMA+'` CHARACTER SET utf8mb4')=='executed'
    assert invoke(scope,'CREATE TABLE `example` (`id` integer)',SCHEMA)=='executed'
    assert invoke(scope,'INSERT INTO `example` VALUES (%s)',SCHEMA)=='executed'
    assert invoke(scope,'DROP DATABASE `'+SCHEMA+'`')=='executed'
    with pytest.raises(ValueError):invoke(scope,'DROP DATABASE `'+SCHEMA+'`')
    assert scope.counts['creates']==scope.counts['drops']==1


@pytest.mark.parametrize('sql',[
    'DROP DATABASE production','CREATE DATABASE production','ALTER DATABASE production CHARACTER SET utf8mb4',
    'UPDATE market_instrument SET active=0','TRUNCATE market_instrument','CREATE USER other IDENTIFIED BY %s',
    'SET GLOBAL read_only=0','SET @@global.read_only=0','SET PERSIST max_connections=200',
    'CALL privileged_procedure()','DO dangerous_function()','USE production',
    'SELECT * FROM `production`.`market_instrument`','SELECT 1; DROP DATABASE production',
    '/* hidden */ DELETE FROM market_instrument',
])
def test_other_schema_and_server_operations_never_reach_executor(sql):
    scope=DisposableMySQLScope(SCHEMA);executor=Mock()
    with pytest.raises(ValueError):invoke(scope,sql,'production',executor)
    executor.assert_not_called()


def test_cross_schema_write_blocked_even_from_owned_database():
    scope=DisposableMySQLScope(SCHEMA);invoke(scope,'CREATE DATABASE '+SCHEMA)
    with pytest.raises(ValueError):invoke(scope,'INSERT INTO `production`.`table` VALUES (%s)',SCHEMA)
    assert invoke(scope,'SELECT * FROM information_schema.tables')=='executed'


@pytest.mark.parametrize('sql',[
    'DROP TABLE IF EXISTS production.table','UPDATE LOW_PRIORITY IGNORE production.table SET x=1',
    'TRUNCATE production.table','CREATE INDEX idx ON production.table (id)',
    'ALTER TABLE example RENAME TO production.example','SELECT * INTO OUTFILE %s FROM example',
    'UPDATE information_schema.tables SET x=1',
])
def test_modifiers_cannot_escape_owned_schema(sql):
    scope=DisposableMySQLScope(SCHEMA);invoke(scope,'CREATE DATABASE '+SCHEMA)
    executor=Mock()
    with pytest.raises(ValueError):invoke(scope,sql,SCHEMA,executor)
    executor.assert_not_called()


def test_create_failure_never_grants_cleanup_ownership():
    scope=DisposableMySQLScope(SCHEMA)
    with pytest.raises(RuntimeError):
        invoke(scope,'CREATE DATABASE '+SCHEMA,execute=Mock(side_effect=RuntimeError('already exists')))
    assert scope.created is False
    with pytest.raises(ValueError):invoke(scope,'DROP DATABASE '+SCHEMA)
