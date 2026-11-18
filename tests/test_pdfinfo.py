import json
import subprocess
from pathlib import Path

import pytest
from click.testing import CliRunner

from dba.commands import pdfinfo


def test_run_pdfinfo_success(tmp_path: Path) -> None:
    pdf_file = tmp_path / 'sample.pdf'
    pdf_file.write_text('dummy pdf content')

    completed = subprocess.CompletedProcess(
        args=['pdfinfo', str(pdf_file)],
        returncode=0,
        stdout='Pages:           19\nEncrypted:       no\n',
        stderr='',
    )

    def fake_run(
        args: list[str],
        capture_output: bool,
        text: bool,
        check: bool,
    ) -> subprocess.CompletedProcess[str]:
        assert args == ['pdfinfo', pdf_file]
        assert capture_output is True
        assert text is True
        assert check is False
        return completed

    result = pdfinfo.run_pdfinfo(pdf_file, fake_run)

    assert result == pdfinfo.CommandResult(
        returncode=0,
        stdout='Pages:           19\nEncrypted:       no\n',
        stderr='',
    )


def test_run_pdfinfo_missing_file(tmp_path: Path) -> None:
    missing_file = tmp_path / 'missing.pdf'

    with pytest.raises(FileNotFoundError, match='File does not exist'):
        pdfinfo.run_pdfinfo(missing_file)


def test_run_pdfinfo_oserror(tmp_path: Path) -> None:
    pdf_file = tmp_path / 'sample.pdf'
    pdf_file.write_text('dummy pdf content')

    def fake_run(
        args: list[str],
        capture_output: bool,
        text: bool,
        check: bool,
    ) -> subprocess.CompletedProcess[str]:
        raise OSError('pdfinfo not found')

    with pytest.raises(RuntimeError, match='Failed to execute `pdfinfo`'):
        pdfinfo.run_pdfinfo(pdf_file, fake_run)


def test_process_result_success() -> None:
    result = pdfinfo.CommandResult(
        returncode=0,
        stdout=(
            'Creator:         Adobe InDesign 17.4 (Macintosh)\n'
            'Producer:        Adobe PDF Library 16.0.7\n'
            'Pages:           19\n'
            'Encrypted:       no\n'
        ),
        stderr='',
    )

    internal_id = 'test-internal-id'
    parsed = pdfinfo.process_result(internal_id, result)

    assert parsed == {
        'internal_id': 'test-internal-id',
        'creator': 'Adobe InDesign 17.4 (Macintosh)',
        'producer': 'Adobe PDF Library 16.0.7',
        'pages': '19',
        'encrypted': 'no',
    }


def test_process_result_ignores_blank_lines() -> None:
    result = pdfinfo.CommandResult(
        returncode=0,
        stdout='\nPages: 19\n\nEncrypted: no\n',
        stderr='',
    )

    internal_id = 'test-internal-id'
    parsed = pdfinfo.process_result(internal_id, result)

    assert parsed == {
        'internal_id': 'test-internal-id',
        'pages': '19',
        'encrypted': 'no',
    }


def test_process_result_nonzero_returncode() -> None:
    result = pdfinfo.CommandResult(
        returncode=1,
        stdout='',
        stderr='Unable to open file',
    )

    internal_id = 'test-internal-id'
    with pytest.raises(ValueError, match='Command failed with exit code 1'):
        pdfinfo.process_result(internal_id, result)


def test_process_result_malformed_line() -> None:
    result = pdfinfo.CommandResult(
        returncode=0,
        stdout='Pages: 19\nthis line is malformed\n',
        stderr='',
    )

    internal_id = 'test-internal-id'
    with pytest.raises(ValueError, match='Malformed output line'):
        pdfinfo.process_result(internal_id, result)


def test_pdfinfo_click_command_success(monkeypatch: pytest.MonkeyPatch) -> None:
    runner = CliRunner()

    command_result = pdfinfo.CommandResult(
        returncode=0,
        stdout='Pages: 19\nEncrypted: no\n',
        stderr='',
    )

    def fake_run_pdfinfo(filename: str) -> pdfinfo.CommandResult:
        assert filename == Path('document.pdf')
        return command_result

    def fake_process_result(internal_id: str, result: pdfinfo.CommandResult) -> dict[str, str]:
        assert internal_id == 'document.pdf'
        assert result is command_result
        return {
            'pages': '19',
            'encrypted': 'no',
        }

    monkeypatch.setattr(pdfinfo, 'run_pdfinfo', fake_run_pdfinfo)
    monkeypatch.setattr(pdfinfo, 'process_result', fake_process_result)

    with runner.isolated_filesystem():
        Path('document.pdf').write_text('dummy')
        result = runner.invoke(pdfinfo.pdfinfo, ['document.pdf'])

    assert result.exit_code == 0
    assert json.loads(result.output) == {
        'pages': '19',
        'encrypted': 'no',
    }


# def test_pdfinfo_click_command_missing_file(monkeypatch: pytest.MonkeyPatch) -> None:
#     runner = CliRunner()

#     def fake_run_pdfinfo(filename: str) -> pdfinfo.CommandResult:
#         raise FileNotFoundError(f"File does not exist: {filename}")

#     monkeypatch.setattr(pdfinfo, "run_pdfinfo", fake_run_pdfinfo)

#     with runner.isolated_filesystem():
#       result = runner.invoke(pdfinfo.pdfinfo, ["missing.pdf"])

#     assert result.exit_code == 0
#     assert json.loads(result.output) is None


def test_pdfinfo_click_command_value_error(monkeypatch: pytest.MonkeyPatch) -> None:
    runner = CliRunner()

    def fake_run_pdfinfo(filename: str) -> pdfinfo.CommandResult:
        return pdfinfo.CommandResult(returncode=1, stdout='', stderr='bad pdf')

    def fake_process_result(internal_id: str, result: pdfinfo.CommandResult) -> dict[str, str]:
        raise ValueError('Command failed with exit code 1: bad pdf')

    monkeypatch.setattr(pdfinfo, 'run_pdfinfo', fake_run_pdfinfo)
    monkeypatch.setattr(pdfinfo, 'process_result', fake_process_result)

    with runner.isolated_filesystem():
        Path('bad.pdf').write_text('dummy')
        result = runner.invoke(pdfinfo.pdfinfo, ['bad.pdf'])

    assert result.exit_code == 0
