# drum-embargo-utilities

## Introduction

Utilities for analyzing and migration DRUM embargo resource policies to
stock DSpace embargo resource policies.

## Prerequisites

* Python 3.14
* [uv](https://github.com/astral-sh/uv)

## Installation

1) Create the virtual environment:

```zsh
$ uv venv --prompt deu
```

2) Activate the environment:

```zsh
$ source .venv/bin/activate
```

3) Install the dependencies:

```zsh
$ uv sync --group dev
```

4) Copy the "env_example" file to ".env":

```zsh
$ cp env_example .env
```

then edit the ".env" file:

```zsh
$ vi .env
```

and filling out the environment variables as appropriate.

## Running commands

1) Switch to the appropriate Kubernetes namespace:

```zsh
$ kubectl config use-context <NAMESPACE>
```

where \<NAMESPACE> is the Kubernetes namespace to use. For example to use the
"test" namespace:

```zsh
$ kubectl config use-context test
```

2) Set up port-forwarding to the "drum-db-0" Postgres pod on port 5432

```zsh
$ kubectl port-forward drum-db-0 5432
```

## Development

### Local Development Setup

\<TODO>

### Code Style

Application code style should generally conform to the guidelines in
[PEP 8](https://www.python.org/dev/peps/pep-0008/). The "ruff" tool
to check compliance with the guidelines can be run using:

```zsh
$ ruff check
```

### Test Coverage Report

A test coverage report can be generated using "pytest-cov":

```zsh
$ pytest --cov=src/deu tests/
```

to generate an HTML report:

```zsh
$ pytest --cov-report html --cov=src/deu tests/
```

The report will be written to the "htmlcov/" directory.

### Python Type Hinting

The application uses Python type hinting (see
[PEP 484](https://www.python.org/dev/peps/pep-0484/)) to document class and
method signatures.

The "mypy" tool can be used to assess issues with the type hinting:

```zsh
$ mypy src/deu --strict --show-error-codes
```

### Remote Attach Debugging

A `DEBUG_PORT` environment variable can be used to enable "remote attach"
debugging:

```zsh
$ DEBUG_PORT=5678 deu <COMMAND>
```

where `<COMMAND>` is the command to debug.

The Python interpreter will wait for a remote debugger to connect before
executing the command.
