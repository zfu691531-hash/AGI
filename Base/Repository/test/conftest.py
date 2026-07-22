"""Safety fixtures for Base repository integration tests."""

from __future__ import annotations

import re
from uuid import uuid4

import pymysql
import pytest

from Base.Repository.connections.mysqlConnection import MySQLConnection


_TEST_DATABASE_PATTERN = re.compile(r"^ric_train_pytest_[0-9a-f]{32}$")


@pytest.fixture(autouse=True)
def isolated_mysql_database(monkeypatch):
    """Redirect every test MySQL connection to a fresh disposable database."""
    original_init = MySQLConnection.__init__
    database_name = f"ric_train_pytest_{uuid4().hex}"
    cleanup_config: dict | None = None

    def isolated_init(self, *args, **kwargs):
        nonlocal cleanup_config
        positional = list(args)
        if len(positional) >= 4:
            positional[3] = database_name
        else:
            kwargs["database"] = database_name

        original_init(self, *positional, **kwargs)
        cleanup_config = {
            "host": self.config["host"],
            "user": self.config["user"],
            "password": self.config["password"],
            "port": self.config["port"],
            "charset": self.config["charset"],
        }

    monkeypatch.setattr(MySQLConnection, "__init__", isolated_init)
    yield

    if cleanup_config is None:
        return
    if not _TEST_DATABASE_PATTERN.fullmatch(database_name):
        raise AssertionError(f"Refusing to remove non-test database: {database_name}")

    connection = pymysql.connect(**cleanup_config, autocommit=True)
    try:
        with connection.cursor() as cursor:
            cursor.execute(f"DROP DATABASE IF EXISTS `{database_name}`")
    finally:
        connection.close()
