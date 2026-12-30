"""Search audit trail in Postgres over verified TLS."""
import os
from functools import lru_cache

import psycopg
from psycopg.rows import dict_row

MAX_ENTRIES = 10
AUDIT_TZ = os.environ.get("AUDIT_TZ", "America/New_York")
COLUMNS = [{"key": k, "label": label, "type": "string"} for k, label in
           (("time", "Time"), ("question", "Question"), ("answer", "Answer"))]


def connect():
    with open(os.environ.get("PGPASSWORD_FILE", "/run/secrets/postgres_root_password")) as file:
        password = file.read().strip()
    return psycopg.connect(
        host=os.environ.get("PGHOST", "postgres"), port=os.environ.get("PGPORT", "5432"),
        dbname="aql", user="aql", password=password, connect_timeout=5,
        sslmode="verify-full", sslrootcert=os.environ.get("PGSSLROOTCERT", "/certs/server.crt"),
    )


@lru_cache(maxsize=1)
def _create_table() -> None:
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS search_audit (
                id       bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                question text NOT NULL,
                answer   text NOT NULL,
                asked_at timestamptz NOT NULL DEFAULT now())""")
        # upgrade a table made by the earlier version; dropping user_id also drops its index
        db.execute("ALTER TABLE search_audit ADD COLUMN IF NOT EXISTS visible boolean NOT NULL DEFAULT true")
        db.execute("ALTER TABLE search_audit DROP COLUMN IF EXISTS user_id, DROP COLUMN IF EXISTS username")


def record(question: str, answer: str) -> None:
    _create_table()
    with connect() as db:  # one transaction: insert and trim together
        # one writer at a time, so concurrent searches can't leave more than the maximum
        db.execute("LOCK TABLE search_audit IN EXCLUSIVE MODE")  # reads still work
        db.execute("INSERT INTO search_audit (question, answer) VALUES (%s, %s)",
                   (question, answer))
        db.execute("""DELETE FROM search_audit WHERE id NOT IN
                      (SELECT id FROM search_audit ORDER BY id DESC LIMIT %s)""", (MAX_ENTRIES,))


def clear() -> None:
    _create_table()
    with connect() as db:
        db.execute("UPDATE search_audit SET visible = false WHERE visible")  # nothing is deleted


def history(limit: int = MAX_ENTRIES) -> dict:
    """Newest first, all searches. Shape matches the frontend QueryResults."""
    _create_table()
    with connect() as db, db.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """SELECT to_char(asked_at AT TIME ZONE %s, 'HH24:MI') AS time, question, answer
               FROM search_audit WHERE visible ORDER BY id DESC LIMIT %s""",
            (AUDIT_TZ, limit))
        return {"columns": COLUMNS, "results": cursor.fetchall()}
