"""
Verifies that requesting embargoed bitstreams returns a page indicating that
access is restricted, with a 401 response.
"""

import csv
import logging
import re
import subprocess
import sys
from collections.abc import Callable
from dateutil import parser as date_parser
from pathlib import Path

import click
from codetiming import Timer
import requests

from deu.batch import CsvWriter, JsonWriter, Writer, run_batch_dict
from deu.command_result import CommandResult

logger = logging.getLogger(__name__)


@click.command(help='Verfies the a Restricted Access page is returned for each bitstream in a CSV')
@click.argument('embargo_csv_path', type=click.Path(path_type=Path, exists=True))
@click.option('--baseurl', type=str, help="base hostname for URLS, i.e., 'https://drum-test.lib.umd.edu'")
@click.option('--output', default='json', help="output format, accepts 'json' (the default) or 'csv'")
@Timer(name='restricted_access_page_check', logger=logger.info)
def restricted_access_page_check(embargo_csv_path: Path, baseurl: str, output: str) -> None:
    logger.info(f'Running {__name__} command')
    logger.info(f'embargo_csv_path: {embargo_csv_path}')
    logger.info(f'output: {output}')

    context = { 'embargo_csv_path': embargo_csv_path, 'baseurl': baseurl, 'output': output }

    headers = [
        'status','bistream_uuid', 'url', 'http_status_code',
        'restricted_access_page_embargo_date', 'expected_embargo_date',
        'embargo_dates_match'
    ]

    if output == 'csv':
        writer: Writer = CsvWriter(csv.DictWriter(sys.stdout,
                                fieldnames=headers,
                                restval='',
                                quoting=csv.QUOTE_MINIMAL))
    else:
        writer = JsonWriter()

    file = Path(embargo_csv_path).open("r", encoding="utf-8")
    reader = csv.DictReader(file)
    run_batch_dict(context, reader, run_restricted_access_page_check, process_result, writer, 'restricted_access_page_check')

def run_restricted_access_page_check(
        context: dict[str, str],
        input: dict[str,str],
        runner: Callable[..., subprocess.CompletedProcess[str]]=subprocess.run
    ) -> CommandResult:
    """
    Retrieve the download page for the bitstream in the CSV line, and verify
    that it is a Restricted Access page with the expected date.

    Args:
        input: a single line from the DRUM embargo CSV file

    Returns:
        A CommandResult for the command
    """

    bitstream_uuid = input['Bitstream ID']
    baseurl = context['baseurl']
    url = f'{baseurl}/bitstreams/{bitstream_uuid}/download'

    # Using 'x-test-network-segment' header so requests aren't rate limiting
    headers = { 'x-test-network-segment': 'vpcinternal' }
    response = requests.get(url, timeout=10, headers=headers)

    status_code: int = response.status_code
    html: str = response.text

    expected_embargo_date = input['End Date']
    if expected_embargo_date == '':
        expected_embargo_date = 'forever'

    restricted_access_page_embargo_date = None
    if "<p> At the request of the author, this document is not available. </p>" in html:
        restricted_access_page_embargo_date = 'forever'
    else:
        embargo_date_regex = r'<p> At the request of the author, this document is not available until ([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4}). </p>'
        match = re.search(embargo_date_regex, html)
        if match:
            month = match.group(1)
            day = match.group(2)
            year = match.group(3)
            full_date_str = f'{month} {day}, {year}'
            full_date = date_parser.parse(full_date_str)
            restricted_access_page_embargo_date = full_date.strftime('%Y-%m-%d')

    embargo_dates_match = expected_embargo_date == restricted_access_page_embargo_date

    retrieve_result = {
        'status': 'OK',
        'bistream_uuid': bitstream_uuid,
        'url': url,
        'http_status_code': str(status_code),
        'restricted_access_page_embargo_date': restricted_access_page_embargo_date,
        'expected_embargo_date': expected_embargo_date,
        'embargo_dates_match': str(embargo_dates_match)
    }

    returncode = 0
    stderr = ''
    if not embargo_dates_match:
        returncode = 1
        retrieve_result['status'] = 'FAIL'
        stderr = f"ERROR: url: {url} - embargo dates do not match '{expected_embargo_date}' != '{restricted_access_page_embargo_date}'"

    if status_code != 401:
        returncode = 1
        retrieve_result['status'] = 'FAIL'
        stderr = f"ERROR: url: {url} - HTTP status was '{status_code}', not 401'"


    command_result = CommandResult(
        returncode = returncode,
        stdout = retrieve_result,
        stderr = stderr
    )

    return command_result


def process_result(context: dict[str, str], result: CommandResult) -> dict[str, str]:
    """
    Convert `echo` stdout from a CommandResult into a dictionary.

    Expected input format is one key-value pair per line, with the key and value
    separated by a colon.

    Args:
        result: The command result containing return code, stdout, and stderr.

    Returns:
        A JSON string representing the parsed stdout.

    Raises:
        ValueError: If the command failed or stdout contains malformed lines.
    """
    if result.returncode != 0:
        raise ValueError(
            f' {result.stderr}'
        )

    parsed: dict[str, str] = result.stdout

    return parsed
