from collections.abc import Iterator
from pathlib import Path


def iter_path_files(path: Path) -> Iterator[Path]:
    if path.is_file():
        yield path
    elif path.is_dir():
        for child in sorted(path.iterdir()):
            if child.is_file():
                yield child
    else:
        raise ValueError(f'Path does not exist: {path}')
