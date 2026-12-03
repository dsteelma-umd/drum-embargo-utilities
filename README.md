# drum-embargo-utilities

## Introduction

Utilities for analyzing and migration DRUM embargo resource policies to
stock DSpace embargo resource policies.

## Application Status

This application is currently an exploratory/proof-of-concept for examining
DRUM embargo issues. It should **NOT** be considered production-ready
(especially the `etd_embargo_cleanup` command, which makes changes to the
database).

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

## Commands

### embargo_checks

Note: Requires port-forwarding to a Postgres database

Examines the "ETD Embargo" resource policies in the database for various
anomalies including:

* ETD Embargo resource policies with start dates
* ETD Embargo resource policies with both dates set
* ETD Embargo resource polcies without dspace_object and matching bitstream
* ...

This command makes no changes to DRUM.

### etd_embargo_cleanup

Cleans up ETD Embargo resource policies, including:

* Delete empty resource policies
  * `resource_type_id=-1 AND action_id=-1`
* Delete ETD Embargo Template policies
  * `resource_type_id=0 AND action_id=0 AND dspace_object IS NULL AND epersongroup_id=<ETD Embargo>`
  * These policies were created by a bug in ETD loader (see LIBDRUM-1095)

Deleted policies are copied to an "etd_embargo_cleanup_backup" table in
Postgres.

**Note:** This command changes the Postgres database! It is designed to be
idempotent, so can be run multiple times.

### restricted_access_page_check

Takes as input a CSV file downloaded from the
"DRUM Customizations | Embargo List" page listing all the DRUM embargoes.

The command verifies that a "Restricted Access" page, with the appropriate
embargo date is returned.

This command makes no changes to DRUM.

#### Running "restricted_access_page_check" against a Local DRUM instance

To run the "restricted_access_page_check" command against a local DRUM
instance at `https://drum-local.lib.umd.edu:4000`, the following changes
are needed to the DRUM Angular setup:

1) Copy the "config/config.dev.yml" file to "config/config.prod.yml":

    ```zsh
    $ cp config/config.dev.yml config/config.prod.yml
    ```

2) Build the Angular front-end in production mode:

    ```zsh
    $ npm run build:prod
    ```

3) Set the `NODE_EXTRA_CA_CERTS` environment variable to point to the SSL
   certificates created as part of the setup:

    ```zsh
    $ export NODE_EXTRA_CA_CERTS=config/certs/drum-local.pem
    ```

4) Run the Angular front-end with server-side rendering enabled:

    ```zsh
    $ npm run serve:ssr
    ```

When running the "restricted_access_page_check" command, use the `--insecure`
flag to suppress SSL checks and warnings:

```zsh
$ deu restricted_access_page_check --insecure --baseurl=https://drum-local.lib.umd.edu:4000 ...
```

## Development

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

### Sample Commands

```zsh
$ deu embargo_checks --baseurl=https://drum-local.lib.umd.edu:4000 --output=csv
$ deu embargo_checks --baseurl=https://drum-local.lib.umd.edu:4000
$ deu etd_embargo_cleanup
```

## License

See the [LICENSE](LICENSE.md) file for license rights and limitations (BSD-3-Clause-Clear).
