import re
from datetime import datetime
from pathlib import Path
import pytest

# Relative location of the license file from the project root
LICENSE_FILE = Path('LICENSE.md')

def test_copyright_year_is_current():
    """
    Verifies that the copyright year in the Clear BSD License matches the
    current year. Fails the test if the year is incorrect or if year
    has not been provided.
    """
    current_year = datetime.now().year

    try:
        with open(LICENSE_FILE, 'r') as f:
            content = f.read()
    except FileNotFoundError:
        pytest.fail(f"ERROR: '{LICENSE_FILE}' not found")

    # Verify that a year has been set
    pattern_year_not_set = r"Copyright \(c\) \[year\] University of Maryland"
    match = re.search(pattern_year_not_set, content)
    assert match is None, f"Copyright year has not been set in '{LICENSE_FILE}'."

    # Retrieve the year from the copyright status
    pattern = r"Copyright \(c\) (\d+) University of Maryland"
    match = re.search(pattern, content)

    assert match is not None, f"Copyright year not found in '{LICENSE_FILE}'. Check the file content."

    extracted_year_str = match.group(1)
    extracted_year = int(extracted_year_str)

    # Compare the extracted year to the current year
    assert extracted_year == current_year, (
        f"Copyright mismatch. Expected year {current_year}, but found {extracted_year} in '{LICENSE_FILE}'"
    )
