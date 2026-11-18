import logging
import os

import debugpy  # noqa: T100

logger = logging.getLogger(__name__)


def enable_debugging_from_env() -> None:
    debug_port = os.getenv('DEBUG_PORT')
    logger.debug(f'debug_port={debug_port}')
    if not debug_port:
        return

    try:
        port = int(debug_port)
    except ValueError as exc:
        raise RuntimeError(f'Invalid DEBUG_PORT value: {debug_port!r}') from exc

    host = os.getenv('DEBUG_HOST', '127.0.0.1')
    wait_for_client = os.getenv('DEBUG_WAIT_FOR_CLIENT', '1').lower() not in {'0', 'false', 'no'}

    debugpy.listen((host, port))  # noqa: T100
    print(f'debugpy listening on {host}:{port}')

    if wait_for_client:
        print('Waiting for debugger to attach...')
        debugpy.wait_for_client()  # noqa: T100
