"""Which database hosts an app's settings point to: each one read whole is named with its settings,
and one that can't be read is named by its setting, never by a part of its value."""

import pytest

from sds.landlord.database_hosts import database_hosts
from sds.landlord.vendors import AppSettings, AppVariables

SECRET = "zzmadeupsecret"


def hosts(hidden=(), **settings):
    found = database_hosts(AppVariables(AppSettings(settings), frozenset(hidden)))
    return dict(found.named), found.unread


@pytest.mark.parametrize(
    ("name", "value", "host"),
    [
        ("DATABASE_URL", f"postgres://u:{SECRET}@Db.example.test:5432/x?sslmode=require", "db"),
        ("ANYTHING", f"mysql+pymysql://u:{SECRET}@db.example.test/x", "db"),
        ("CACHE", f"rediss://:{SECRET}@db.example.test:6379/0", "db"),
        ("MONGO_URL", f"mongodb+srv://u:{SECRET}@db.example.test/x", "db"),
        ("PGHOST", "db.example.test", "db"),
        ("SHOP_DB_HOST", "db.example.test:5432", "db"),
        ("REDIS_HOST", "db.example.test", "db"),
        ("DB_READ_HOST", "db.example.test", "db"),
        ("DB_HOST_REPLICA", "db.example.test", "db"),
        ("MYSQL_HOST_2", "db.example.test", "db"),
    ],
)
def test_a_host_read_whole_is_named_with_its_setting(name, value, host):
    assert hosts(**{name: value}) == ({f"{host}.example.test": (name,)}, ())


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("DATABASE_URL", f"postgres://u:p@{SECRET}@db.example.test/x"),
        ("DATABASE_URL", f"postgres://u:p/{SECRET}@db.example.test/x"),
        ("DATABASE_URL", "mongodb://a.example.test,b.example.test/x"),
        ("DATABASE_URL", "postgres://a.example.test/x?host=b.example.test"),
        ("JDBC", f"jdbc:postgresql://db.example.test/x?password={SECRET}"),
        ("DSN", f"host=db.example.test dbname=x password={SECRET}"),
        ("DSN", f"host=db.example.test password={SECRET}"),
        ("CONNECTION", f"Server=db.example.test;Database=x;Password={SECRET}"),
        ("PGSERVICEFILE", "/etc/made-up"),
        ("DB_HOST", "/var/run/made-up"),
    ],
)
def test_a_host_that_cant_be_read_is_named_by_its_setting_alone(name, value):
    assert hosts(**{name: value}) == ({}, (name,))


def test_other_settings_point_to_none_and_a_hidden_one_isnt_passed_over():
    settings = {"THEME": "dark", "SITE": "https://db.example.test", "DB_HOST": "", "DB_NAME": "x"}
    settings |= {"DB_HOST_PORT": "5432", "DB_SERVER_VERSION": "16"}
    assert hosts(hidden=("LOCKED",), **settings) == ({}, ("LOCKED",))
