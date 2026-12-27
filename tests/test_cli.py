import pytest

from clinicaflow.cli import main

REQUIRED_FILES = (
    "patients.csv",
    "conditions.csv",
    "medications.csv",
    "observations.csv",
)


@pytest.fixture(autouse=True)
def clear_clinicaflow_environment(monkeypatch):
    monkeypatch.delenv("CLINICAFLOW_DATA_DIR", raising=False)
    monkeypatch.delenv("CLINICAFLOW_LOG_LEVEL", raising=False)


@pytest.fixture
def dataset(tmp_path):
    folder = tmp_path / "folder with spaces"
    folder.mkdir()
    for filename in REQUIRED_FILES:
        (folder / filename).write_text("synthetic marker\n", encoding="utf-8")
    return folder


def test_cli_option_overrides_environment(dataset, monkeypatch, capsys):
    monkeypatch.setenv("CLINICAFLOW_DATA_DIR", "private-fallback")
    monkeypatch.setenv("CLINICAFLOW_LOG_LEVEL", "ERROR")
    assert main(["--data-dir", str(dataset), "--log-level", "info"]) == 0
    output = capsys.readouterr().err
    assert "All four required CSV files are present" in output
    assert str(dataset) not in output
    assert "synthetic marker" not in output


def test_environment_defaults(dataset, monkeypatch, capsys):
    monkeypatch.setenv("CLINICAFLOW_DATA_DIR", str(dataset))
    monkeypatch.setenv("CLINICAFLOW_LOG_LEVEL", "WARNING")
    assert main([]) == 0
    assert capsys.readouterr().err == ""


def test_missing_folder_setting(capsys):
    assert main([]) == 2
    assert "Set --data-dir or CLINICAFLOW_DATA_DIR" in capsys.readouterr().err


def test_missing_directory_error_omits_path(tmp_path, capsys):
    unknown = tmp_path / "private-folder-name"
    assert main(["--data-dir", str(unknown)]) == 2
    output = capsys.readouterr().err
    assert "Data directory is missing" in output
    assert unknown.name not in output


def test_missing_file_error_lists_only_expected_file(dataset, capsys):
    (dataset / "patients.csv").unlink()
    (dataset / "patients.csv").mkdir()
    assert main(["--data-dir", str(dataset)]) == 2
    assert capsys.readouterr().err == "ERROR: Missing required files: patients.csv\n"


def test_invalid_log_level_error_omits_value(dataset, monkeypatch, capsys):
    monkeypatch.setenv("CLINICAFLOW_LOG_LEVEL", "private-setting")
    assert main(["--data-dir", str(dataset)]) == 2
    output = capsys.readouterr().err
    assert "Log level must be" in output
    assert "private-setting" not in output


def test_invalid_argument_error_omits_value(capsys):
    with pytest.raises(SystemExit) as error:
        main(["--unexpected", "private-argument"])
    assert error.value.code == 2
    output = capsys.readouterr().err
    assert "Invalid command line" in output
    assert "private-argument" not in output
