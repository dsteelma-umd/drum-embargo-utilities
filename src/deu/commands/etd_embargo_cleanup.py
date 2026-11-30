#!/usr/bin/env python3
"""Move resourcepolicy rows into a backup table in multiple rounds."""

from dataclasses import dataclass, field

import click
import logging
import psycopg
from psycopg.rows import dict_row
import os
from psycopg import sql

SOURCE_TABLE = "resourcepolicy"
BACKUP_TABLE = "etd_embargo_cleanup_backup"

logger = logging.getLogger(__name__)

@dataclass(frozen=True)
class Round:
    name: str
    where: sql.Composable  # developer-authored SQL, never user input
    params: tuple = field(default_factory=tuple)


def fetch_epersongroup_uuid(conn: psycopg.Connection, group_name: str) -> str:
    sql_query = """
        SELECT *
        FROM epersongroup
        WHERE name = %(group_name)s;
    """
    sql_params = { 'group_name': group_name }

    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(sql_query, sql_params)
        cur.execute(sql_query, sql_params)
        results = cur.fetchall()
        row_count = len(results)
        if row_count > 1:
            raise Exception(f"More than one entry found for '{group_name}' group in 'epersongroup' table!")
        return results[0]['uuid']

def run_round(conn: psycopg.Connection, rnd: Round, columns: list[str]) -> int:
    src = sql.Identifier(SOURCE_TABLE)
    bak = sql.Identifier(BACKUP_TABLE)
    cols = sql.SQL(", ").join(sql.Identifier(c) for c in columns)

    # Delete and copy in one statement so a row is never removed unbacked.
    query = sql.SQL(
        "WITH moved AS ("
        "  DELETE FROM {src} WHERE {where} RETURNING {cols}"
        ") "
        "INSERT INTO {bak} ({cols}) "
        "SELECT {cols} FROM moved"
    ).format(src=src, bak=bak, where=rnd.where, cols=cols)

    return conn.execute(query, rnd.params).rowcount


def prepare_backup_table(conn: psycopg.Connection) -> list[str]:
    src = sql.Identifier(SOURCE_TABLE)
    bak = sql.Identifier(BACKUP_TABLE)

    conn.execute(
        sql.SQL("CREATE TABLE IF NOT EXISTS {} (LIKE {} INCLUDING DEFAULTS)")
        .format(bak, src)
    )
    # Records which round moved each row (and when).
    conn.execute(
        sql.SQL("ALTER TABLE {} ADD COLUMN IF NOT EXISTS cleanup_round text")
        .format(bak)
    )
    conn.execute(
        sql.SQL(
            "ALTER TABLE {} ADD COLUMN IF NOT EXISTS "
            "backed_up_at timestamptz NOT NULL DEFAULT now()"
        ).format(bak)
    )

    cur = conn.execute(sql.SQL("SELECT * FROM {} LIMIT 0").format(src))
    if cur.description is None:
        raise RuntimeError(f"Could not read column metadata for {SOURCE_TABLE}")
    return [d.name for d in cur.description]


@click.command()
@click.option("--apply", is_flag=True, default=False,
              help="Run every round, report counts, then roll everything back.")
@click.option("--round", "only", multiple=True,
              help="Run only the named round(s). Repeatable.")
@click.option("--host", required=False,
              help="Hostname of the Postgres database")
@click.option("--port", required=False,
              help="Port of the Postgres database")
@click.option("--user", required=False,
              help="Username of the Postgres user")
@click.option("--password", required=False,
              help="Password of the Postgres user")
def etd_embargo_cleanup(host: str, port: str, user: str, password: str, apply: bool, only: tuple[str, ...]) -> None:
    dryrun = not apply

    if host is None and os.getenv('POSTGRES_HOST', None) is not None:
        host = os.getenv('POSTGRES_HOST', None)

    if port is None and os.getenv('POSTGRES_PORT', None) is not None:
        port = os.getenv('POSTGRES_PORT', None)

    if user is None and os.getenv('POSTGRES_USER', None) is not None:
        user = os.getenv('POSTGRES_USER', None)

    if password is None and os.getenv('POSTGRES_PASSWORD', None) is not None:
        password = os.getenv('POSTGRES_PASSWORD', None)

    DB_CONFIG:dict = {
        "host": host,
        "port": port,
        "user": user,
        "password": password
    }

    logger.info(f"Database host: {host}:{port}")
    logger.info(f"User: {user}")

    prefix = "[dryrun] " if dryrun else ""
    total = 0

    ETD_EMBARGO_GROUP_NAME = 'ETD Embargo'

    etd_embargo_group_uuid = ''
    with psycopg.connect(**DB_CONFIG) as conn:
        ETD_EMBARGO_GROUP_NAME = 'ETD Embargo'
        etd_embargo_group_uuid = fetch_epersongroup_uuid(conn, ETD_EMBARGO_GROUP_NAME)
        logger.info(f"'{ETD_EMBARGO_GROUP_NAME}' uuid = {etd_embargo_group_uuid}")


    # Rounds run in order. Later rounds only see rows earlier rounds left behind.
    ROUNDS = [
        Round(
            name="delete-empty-resource-policies",
            where=sql.SQL("resource_type_id = %s AND action_id=%s"),
            params=(-1,-1),
        ),
        Round(
            name="delete-etd-embargo-template-policies",
            where=sql.SQL(
                # action_id=0 - READ
                # resource_type_id=0 - BITSTREAM
                "resource_type_id=0 AND action_id=0 AND dspace_object IS NULL AND epersongroup_id=%s",
            ),
            params=(etd_embargo_group_uuid,),
        ),
        # Round(
        #     name="expired-embargo",
        #     where=sql.SQL("end_date < %s"),
        #     params=("2020-01-01",),
        # ),
    ]
    rounds = [r for r in ROUNDS if not only or r.name in only]
    unknown = set(only) - {r.name for r in ROUNDS}
    if unknown:
        raise click.BadParameter(f"Unknown round(s): {', '.join(sorted(unknown))}")



    with psycopg.connect(**DB_CONFIG) as conn:
        # force_rollback=True discards all work at the end of the block, so a
        # dry run reports accurate counts (including effects of earlier rounds)
        # while leaving the database untouched.
        with conn.transaction(force_rollback=dryrun):
            columns = prepare_backup_table(conn)
            for i, rnd in enumerate(rounds, start=1):
                count = run_round(conn, rnd, columns)
                total += count
                click.echo(f"{prefix}Round {i}/{len(rounds)} "
                           f"[{rnd.name}]: {count} row(s) deleted" )

    if dryrun:
        click.echo(f"{prefix}{total} row(s) would be deleted. No changes made.")
    else:
        click.echo(f"Done. {total} row(s) deleted and moved to {BACKUP_TABLE}.")

