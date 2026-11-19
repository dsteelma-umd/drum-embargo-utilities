"""Echoes the input to the output."""

import csv
import io
import logging
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import click
from codetiming import Timer

from deu.batch import CsvWriter, JsonWriter, Writer, run_batch
from deu.command_result import CommandResult

logger = logging.getLogger(__name__)


@click.command(help='Echoes each line from the given file to the output')
@click.argument('input', type=str, help="The string to echo, or the filepath containing the strings to echo")
@click.option('--output', default='json', help="output format, accepts 'json' (the default) or 'csv'")
@Timer(name='echo', logger=logger.info)
def echo(input: str, output: str) -> None:
    logger.info(f'Running {__name__} command')

    headers = [
        'internal_id', 'input'
    ]

    input_path = Path(input)
    is_path = input_path.exists()
    if is_path:
       reader = Path(input_path).open("r", encoding="utf-8")
    else:
        reader = io.StringIO(input, newline="\n")

    if output == 'csv':
        writer: Writer = CsvWriter(csv.DictWriter(sys.stdout,
                                fieldnames=headers,
                                restval='',
                                quoting=csv.QUOTE_MINIMAL))
    else:
        writer = JsonWriter()

    run_batch(reader, run_echo, process_result, writer, 'echo')

def run_echo(
        input: str,
        runner: Callable[..., subprocess.CompletedProcess[str]]=subprocess.run
    ) -> CommandResult:
    """
    Run the `echo` command on a string, returning it to stdout.

    Args:
        input: the string to echo

    Returns:
        A CommandResult for the command
    """

    # try:
    #     result: subprocess.CompletedProcess[str] = runner(
    #         ['echo', input],
    #         capture_output=True,
    #         text=True,
    #         check=False,
    #     )
    # except OSError as exc:
    #     raise RuntimeError('Failed to execute `echo`. Is it installed and on PATH?') from exc

    command_result = CommandResult(
        returncode = 0,
        stdout = input,
        stderr = ''
    )

    return command_result


def process_result(internal_id: str, result: CommandResult) -> dict[str, str]:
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
            f'Command failed with exit code {result.returncode}: {result.stderr.strip()}'
        )

    parsed: dict[str, str] = {'internal_id': internal_id}

    for raw_line in result.stdout.splitlines():
        line: str = raw_line.strip()

        # if not line:
        #     continue

        # if ':' not in line:
        #     raise ValueError(f'Malformed output line: {raw_line!r}')

        # key, value = line.split(':', 1)
        # normalized_key = key.strip().lower().replace(' ', '_')
        # parsed[normalized_key] = value.strip()
        parsed['input'] = line

    return parsed
