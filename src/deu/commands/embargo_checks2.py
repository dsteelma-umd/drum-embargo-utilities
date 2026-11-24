"""
Verifies that requesting embargoed bitstreams returns a page indicating that
access is restricted, with a 401 response.
"""

import copy
import csv
import logging
import re
import subprocess
import sys
import urllib3
from collections.abc import Callable
from dateutil import parser as date_parser
from pathlib import Path

import click
from codetiming import Timer
import requests
import psycopg
from psycopg.rows import dict_row

from deu.batch import CsvWriter, JsonWriter, Writer, run_batch_dict
from deu.command_result import CommandResult
from typing import Any
from collections.abc import Callable, Iterator, Mapping
import os
from contextlib import contextmanager
from deu.resource_policy_converter import ResourcePolicyConvert

logger = logging.getLogger(__name__)

@contextmanager
def get_db_connection():
    """Context manager for database connections.

    Ensures proper cleanup even if errors occur.
    """
    DB_CONFIG:dict = {
        "host": os.getenv("POSTGRES_HOST"),
        "port": os.getenv("POSTGRES_PORT"),
        "user": os.getenv("POSTGRES_USER"),
        "password": os.getenv("POSTGRES_PASSWORD")
    }

    conn = psycopg.connect(**DB_CONFIG)
    try:
        yield conn
    finally:
        conn.close()
        logger.debug("Database connection closed.")

@contextmanager
def get_db_cursor(conn: psycopg.Connection):
    """Context manager for database cursors.

    Creates a cursor, applies row factory, and ensures cleanup.
    Can be nested safely with other cursors.
    """
    cursor = conn.cursor(row_factory=dict_row)
    try:
        yield cursor
    finally:
        cursor.close()


def fetch_epersongroup_uuid(conn: psycopg.Connection, group_name: str):
    with get_db_cursor(conn) as cur:
        sql_query = """
            SELECT *
            FROM epersongroup
            WHERE name = %(group_name)s;
        """
        sql_params = { 'group_name': group_name }

        cur.execute(sql_query, sql_params)
        results = cur.fetchall()
        row_count = len(results)
        if row_count > 1:
            raise Exception(f"More than one entry found for '{group_name}' group in 'epersongroup' table!")
        return results[0]['uuid']


def stream_resource_policies(
    conn: psycopg.Connection,
    group_uuid: str
) -> Iterator[dict[str, str]]:
    """Stream resource policies from the database
    """

    cursor = conn.cursor(row_factory=dict_row)
    sql_query = f"""
        SELECT rp.*, b.uuid as bitstream_uuid
        FROM resourcepolicy rp
        LEFT JOIN bitstream b ON rp.dspace_object = b.uuid
        WHERE rp.epersongroup_id = %(group_uuid)s
    """

    sql_params = { 'group_uuid': group_uuid }
    cursor.execute(sql_query, sql_params)
    yield from cursor


@click.command(help='Performs various sanity checks for embargoes')
@click.option('--baseurl', type=str, help="base hostname for URLS, i.e., 'https://drum-test.lib.umd.edu'")
@click.option('--output', default='json', help="output format, accepts 'json' (the default) or 'csv'")
@Timer(name='embargo_checks2', logger=logger.info)
def embargo_checks2(baseurl: str, output: str) -> None:
    logger.info(f'Running {__name__} command')
    logger.info(f'baseurl: {baseurl}')
    logger.info(f'output: {output}')

    context:dict[str, Any] = { 'baseurl': baseurl, 'output': output }

    headers = [
        'status', 'reason', 'policy_id', 'resource_type_id', 'resource_id',
        'action_id', 'start_date', 'end_date', 'rpname', 'rptype',
        'rpdescription', 'eperson_id', 'epersongroup_id', 'dspace_object',
        'bitstream_uuid', 'item_uuid'
    ]

    if output == 'csv':
        writer: Writer = CsvWriter(csv.DictWriter(sys.stdout,
                                fieldnames=headers,
                                restval='',
                                quoting=csv.QUOTE_MINIMAL))
    else:
        writer = JsonWriter()



    with get_db_connection() as conn:
        context['db_connection'] = conn
        ETD_EMBARGO_GROUP_NAME = 'ETD Embargo'
        etd_embargo_group_uuid = fetch_epersongroup_uuid(conn, ETD_EMBARGO_GROUP_NAME)
        reader = stream_resource_policies(conn, etd_embargo_group_uuid)
        run_batch_dict(context, reader, run_embargo_checks2, process_result, writer, 'embargo_checks2')

def run_embargo_checks2(
        context: dict[str, Any],
        input: dict[str,str],
        runner: Callable[..., subprocess.CompletedProcess[str]]=subprocess.run
    ) -> CommandResult:
    """
    Determines if a given resource policy is valid, providing a reason for
    and invalid policy

    Args:
        input: a resource policy from the query

    Returns:
        A CommandResult for the command
    """

    resource_policy = copy.deepcopy(input)
    resource_policy['status'] = 'OK'
    resource_policy['reason'] = ''


    # Check dates
    start_date = resource_policy['start_date']
    end_date = resource_policy['end_date']

    if start_date is None and end_date is None:
        # OK - Forever embargo
        pass
    elif start_date is not None and end_date is None:
        # FAIL - ETD Embargoes should not have start dates
        resource_policy['status'] = 'FAIL'
        resource_policy['reason'] = 'ETD_EMBARGO_WITH_START_DATE'
    elif start_date is None and end_date is not None:
        # OK - Dated Embargo
        pass
    elif start_date is not None and end_date is not None:
        resource_policy['status'] = 'FAIL'
        resource_policy['reason'] = 'ETD_EMBARGO_WITH_START_AND_END_DATES'
    else:
        # Shouldn't happen
        raise Exception(f"Can't categorize start/end dates in {resource_policy}")


    check_result = resource_policy

    returncode = 0 if resource_policy['status'] == 'OK' else 1
    stderr = resource_policy['reason']


    command_result = CommandResult(
        returncode = returncode,
        stdout = check_result,
        stderr = stderr
    )

    return command_result


def process_result(context: dict[str, Any], result: CommandResult) -> dict[str, Any]:
    """
    Process the CommandResult into a Dict
    """
    conn = context['db_connection']
    baseurl = context['baseurl']


    with get_db_cursor(conn) as cur:
        policy = result.stdout
        status = policy.get('status', 'UNKNOWN')
        reason = policy.get('reason', 'NO_STATUS')
        return ResourcePolicyConvert.parse_resource_policy(status, reason, cur, baseurl, policy)
