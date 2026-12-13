import os
import ssl
from typing import Optional

import pg8000.dbapi

_connection: Optional[pg8000.dbapi.Connection] = None


def ssl_context():
    if os.environ.get("DB_SSL", "true").lower() == "false":
        return None
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


def connect() -> pg8000.dbapi.Connection:
    return pg8000.dbapi.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ.get("DB_PORT", "5432")),
        database=os.environ["DB_NAME"],
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        ssl_context=ssl_context(),
        timeout=5,
    )


def get_connection() -> pg8000.dbapi.Connection:
    global _connection
    if _connection is None:
        _connection = connect()
        _connection.autocommit = True
    return _connection


def reset_connection() -> None:
    global _connection
    if _connection is not None:
        try:
            _connection.close()
        except Exception:
            pass
    _connection = None


def run_query(sql: str, params=()):
    connection = get_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(sql, params)
        return cursor.fetchall() if cursor.description else cursor.rowcount
    except (pg8000.dbapi.InterfaceError, OSError):
        reset_connection()
        raise
    finally:
        cursor.close()
