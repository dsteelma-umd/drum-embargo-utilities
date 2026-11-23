import logging
import pkgutil
from importlib import import_module

import click

from deu import VERSION, commands
from deu.debug import enable_debugging_from_env
from dotenv import load_dotenv

logger = logging.getLogger(__name__)


class DynamicCLI(click.Group):
    def list_commands(self, ctx: click.Context) -> list[str]:
        return [m.name for m in pkgutil.iter_modules(commands.__path__)]

    def get_command(self, ctx: click.Context, cmd_name: str) -> click.Command:
        try:
            module = import_module(f'deu.commands.{cmd_name}')
        except ModuleNotFoundError as e:
            raise click.UsageError(f'Unrecognized command: {cmd_name}') from e
        for name in dir(module):
            attr = getattr(module, name)
            if isinstance(attr, click.Command):
                return attr

        # raise a usage error if no matching command can be found
        raise click.UsageError(f'Unrecognized command: {cmd_name}')


def set_logging_verbosity(verbosity: int) -> None:
    """Set logger verbosity level."""
    if verbosity == 0:
        logging.basicConfig(format='%(levelname)s:%(message)s', level=logging.WARNING)
    elif verbosity == 1:
        logging.basicConfig(format='%(levelname)s:%(message)s', level=logging.INFO)
    elif verbosity == 2:
        logging.basicConfig(format='%(levelname)s:%(message)s', level=logging.DEBUG)


def set_log_file(log_file_name: str | None) -> None:
    """Add a logging handler to write to a file"""
    if log_file_name is not None:
        handler = logging.FileHandler(log_file_name)
        logging.getLogger('root').addHandler(handler)


@click.command(
    name='deu',
    help='DRUM Embargo Utilities',
    cls=DynamicCLI
)
@click.version_option(VERSION, '--version', '-V', prog_name='deu')
@click.option(
    '-v', '--verbose', 'verbosity',
    default=1,
    help="""\b
            Set verbosity logging output level.
            0 = Warning
            1 = Info (default)
            2 = Debug""",
)
@click.option(
    '--log-file', 'log_file_name',
    type=click.Path(dir_okay=False, writable=True),
    help='Send a copy of logging output to this file',
)

def main(verbosity: int, log_file_name: str | None = None) -> None:
    set_logging_verbosity(verbosity)
    set_log_file(log_file_name)
    enable_debugging_from_env()
    load_dotenv()
    logger.info(f'deu version {VERSION}')

if __name__ == '__main__':
    main()
