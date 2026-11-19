import csv
import json
import logging
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path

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

# def run_once(
#         command: Callable[[str], CommandResult],
#         result_processor: Callable[[str, CommandResult], Mapping[str, str | int]],
#         writer: Writer,
#         command_name: str,
# ) -> None:
#     """
#     Run a command once.
#     """

# def run_batch(
#         reader: list[str],
#         command: Callable[[str], CommandResult],
#         result_processor: Callable[[str, CommandResult], Mapping[str, str | int]],
#         writer: Writer,
#         command_name: str,
# ) -> None:
#     """
#     Iterate over the lines in the given reader, applying command to each,
#     and write the results as JSON or CSV to stdout. Failures are logged as
#     warnings after the batch completes.

#     Args:
#         reader: the lines to process
#         command: Callable that takes a Path and returns a result dict,
#             raising ValueError on failure.
#         output: 'json' or 'csv'.
#         command_name: Name used in log message (e.g. 'pdfinfo').
#     """
#     logger.info(f'Running {command_name} command')

#     failed_lines: list[dict[str, str]] = []

#     for line in reader:
#         try:
#             command_result = command(line)
#             result = result_processor(line, command_result)
#         except ValueError as ve:
#             failed_lines.append({'line': str(line), 'error': str(ve)})
#             continue

#         writer.write(result)

#     logger.info(f'Done running {command_name} command')

#     if failed_lines:
#         logger.warning(f'There were {len(failed_lines)} lines that could not be processed.')
#         for failure in failed_lines:
#             logger.warning(f"line: {failure['line']}, error: {failure['error']}")


def run_batch(
        reader: Iterator[str],
        command: Callable[[str], CommandResult],
        result_processor: Callable[[str, CommandResult], Mapping[str, str | int]],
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

    failed_lines: list[dict[str, str]] = []

    for line in reader:
        line = line.rstrip("\n")
        try:
            command_result = command(line)
            result = result_processor(line, command_result)
        except ValueError as ve:
            failed_lines.append({'line': str(line), 'error': str(ve)})
            continue

        writer.write(result)

    logger.info(f'Done running {command_name} command')

    if failed_lines:
        logger.warning(f'There were {len(failed_lines)} lines that could not be processed.')
        for failure in failed_lines:
            logger.warning(f"line: {failure['line']}, error: {failure['error']}")


def run_batch_dict(
        context: dict[str, str],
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

    failed_lines: list[dict[str, str]] = []

    for line in reader:
        try:
            command_result = command(context, line)
            result = result_processor(context, command_result)
        except ValueError as ve:
            failed_lines.append({'line': str(line), 'error': str(ve)})
            continue

        writer.write(result)

    logger.info(f'Done running {command_name} command')

    if failed_lines:
        logger.warning('---- Errors ----')
        for failure in failed_lines:
            error_message = failure['error']
            if logger.getEffectiveLevel() <= logging.DEBUG:
                error_message = f"{error_message}\n{failure['line']}"
            logger.warning(f"{error_message}")
        logger.info(f'FAILURE: There were {len(failed_lines)} lines that could not be processed.')
    else:
        logger.info('SUCCESS: Run successful with no errors')

# def run_batch_path(
#         reader: Iterator[Path],
#         command: Callable[[Path], CommandResult],
#         result_processor: Callable[[str, CommandResult], Mapping[str, str | int]],
#         writer: Writer,
#         command_name: str,
# ) -> None:
#     """
#     Iterate over files at input_path, applying process_file to each, and
#     write the results as JSON or CSV to stdout. Failures are logged as
#     warnings after the batch completes.

#     Args:
#         input_path: File or directory to process.
#         process_file: Callable that takes a Path and returns a result dic,
#             raising ValueError on failure.
#         output: 'json' or 'csv'.
#         command_name: Name used in log message (e.g. 'pdfinfo').
#     """
#     logger.info(f'Running {command_name} command')

#     failed_files: list[dict[str, str]] = []

#     for file in reader:
#         try:
#             command_result = command(file)
#             result = result_processor(file.name, command_result)
#         except ValueError as ve:
#             failed_files.append({'file': str(file), 'error': str(ve)})
#             continue

#         writer.write(result)

#     logger.info(f'Done running {command_name} command')

#     if failed_files:
#         logger.warning(f'There were {len(failed_files)} files that could not be processed.')
#         for failure in failed_files:
#             logger.warning(f"file: {failure['file']}, error: {failure['error']}")

