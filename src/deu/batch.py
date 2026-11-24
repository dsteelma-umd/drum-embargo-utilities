import csv
import json
import logging
from collections.abc import Callable, Iterator, Mapping
from typing import Any, NamedTuple

from deu.command_result import CommandResult

logger = logging.getLogger(__name__)


class Writer:
    """
    Abstract class that encapsulates a writing a row to an output.

    Subclasses should implement the "write" method.
    """

    def write(self, output: Mapping[str, str | int]) -> None:
        raise NotImplementedError

class CsvWriter(Writer):
    def __init__(self, writer: csv.DictWriter[str]) -> None:
        self.writer = writer
        self.first_row = True

    def write(self, output: Mapping[str, str | int]) -> None:
        if self.first_row:
            self.writer.writeheader()
            self.first_row = False

        self.writer.writerow(output)

class JsonWriter(Writer):
    def write(self, output: Mapping[str, str | int]) -> None:
        print(json.dumps(output, indent=2))


def run_batch_dict(
        context: dict[str, Any],
        reader: Iterator[dict[str,str]],
        command: Callable[[dict[str,str], dict[str,str]], CommandResult],
        result_processor: Callable[[dict[str,str], CommandResult], Mapping[str, str | int]],
        writer: Writer,
        command_name: str,
) -> None:
    """
    Iterate over the lines in the given reader, applying command to each,
    and write the results as JSON or CSV to stdout. Failures are logged as
    warnings after the batch completes.

    Args:
        reader: the lines to process
        command: Callable that takes a Path and returns a result dict,
            raising ValueError on failure.
        output: 'json' or 'csv'.
        command_name: Name used in log message (e.g. 'pdfinfo').
    """
    logger.info(f'Running {command_name} command')
    logger.info(f'\tcontext: {context}')


    class FailedResult(NamedTuple):
        command_result: CommandResult
        input: dict[str, str]

    failed_lines: list[FailedResult] = []


    lines_processed = 0
    for line in reader:
        lines_processed += 1
        command_result = command(context, line)
        result = result_processor(context, command_result)
        if command_result.returncode != 0:
            failed_lines.append(FailedResult(command_result=command_result, input=line))
        writer.write(result)

    logger.info(f'Done running {command_name} command')

    if failed_lines:
        logger.warning('---- Errors ----')
        for failure in failed_lines:
            error_message = failure.command_result.stderr
            if logger.getEffectiveLevel() <= logging.DEBUG:
                error_message = f"{error_message}\n{failure.input}"
            logger.warning(f"{error_message}")

    logger.info(f'Processed {lines_processed} lines')
    if failed_lines:
        logger.info(f'FAILURE: There were {len(failed_lines)} lines that could not be processed.')
    else:
        logger.info('SUCCESS: Run successful with no errors')
