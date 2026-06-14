import psycopg2
from psycopg2.extensions import connection

from database.config import get_database_config


def get_connection() -> connection:
    config = get_database_config()

    return psycopg2.connect(
        host=config.host,
        port=config.port,
        dbname=config.database,
        user=config.user,
        password=config.password,
    )
