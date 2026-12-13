import os

from common import db

SCHEMA_PATH = os.path.join(os.path.dirname(os.path.abspath(db.__file__)), "schema.sql")


def handler(event, context):
    with open(SCHEMA_PATH, encoding="utf-8") as handle:
        statements = [item.strip() for item in handle.read().split(";") if item.strip()]
    for statement in statements:
        db.run_query(statement)
    return {"applied": len(statements)}
