from dataclasses import dataclass


@dataclass(frozen=True)
class CommandResult[T]:
    returncode: int
    stdout: T
    stderr: T
