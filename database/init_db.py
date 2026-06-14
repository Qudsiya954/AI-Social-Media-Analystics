from pathlib import Path

from database.connection import get_connection


SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def initialize_database() -> None:
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")

    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(schema_sql)

    print("Database tables and indexes created successfully.")


if __name__ == "__main__":
    initialize_database()