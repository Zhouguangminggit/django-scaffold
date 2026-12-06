from argparse import Namespace
from subprocess import CompletedProcess
from unittest.mock import Mock

import pytest

from scripts import startup


@pytest.mark.parametrize("windows", [False, True])
def test_startup_reports_old_node_with_upgrade_steps(monkeypatch, capsys, windows):
    monkeypatch.setattr(startup, "IS_WINDOWS", windows)
    monkeypatch.setattr(startup.shutil, "which", lambda name: name)
    run = Mock(return_value=CompletedProcess(["node"], 0, stdout="v20.19.0\n"))
    monkeypatch.setattr(startup, "run_cmd", run)

    with pytest.raises(SystemExit, match="1"):
        startup.check_frontend_prerequisites()

    output = capsys.readouterr().out
    assert "v20.19.0" in output
    assert "Node.js 22+" in output
    assert "nvm-windows" in output if windows else "nvm use 22" in output
    assert "https://nodejs.org/" in output
    run.assert_called_once_with(["node", "--version"], capture=True, check=False)


@pytest.mark.parametrize("windows,command", [(False, "build"), (True, "build:win")])
def test_startup_checks_both_kernels_and_javascript(tmp_path, monkeypatch, windows, command):
    monkeypatch.setattr(startup, "IS_WINDOWS", windows)
    monkeypatch.setattr(startup, "PROJECT_ROOT", tmp_path)
    run = Mock()
    monkeypatch.setattr(startup, "run_cmd", run)

    for asset in ("css/dist/base.css", "css/dist/flyonui.css", "js/dist/echarts.min.js"):
        path = tmp_path / "static" / asset
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("built")
    flyonui_js = tmp_path / "static/js/dist/flyonui.js"
    with pytest.raises(SystemExit, match="1"):
        startup.build_css()
    flyonui_js.write_text("built")
    run.reset_mock()

    startup.build_css()

    assert [call.args[0] for call in run.call_args_list] == [
        ["npm", "ci", "--include=dev"],
        ["npm", "run", command],
    ]


def test_repeat_startup_reuses_setup_and_repairs_missing_assets(tmp_path, monkeypatch):
    venv_python = tmp_path / ".venv/bin/python"
    venv_python.parent.mkdir(parents=True)
    venv_python.touch()
    for filename in (".env", "db.sqlite3", "uv.lock", "pyproject.toml"):
        (tmp_path / filename).touch()

    monkeypatch.delenv("DJANGO_SETTINGS_MODULE", raising=False)
    monkeypatch.setattr(startup, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(startup, "VENV_PYTHON", str(venv_python))
    steps = Mock()
    for name in (
        "check_prerequisites",
        "check_frontend_prerequisites",
        "install_python_deps",
        "build_css",
        "run_migrations",
        "init_data",
        "start_server",
    ):
        monkeypatch.setattr(startup, name, getattr(steps, name))
    args = Namespace(
        setup=False, skip_css=False, simpleui=False, no_admin=False, host="127.0.0.1", port=8000
    )
    monkeypatch.setattr(startup, "parse_args", lambda: args)

    startup.main()
    assert [call[0] for call in steps.mock_calls] == [
        "check_frontend_prerequisites",
        "check_prerequisites",
        "install_python_deps",
        "build_css",
        "run_migrations",
        "init_data",
        "start_server",
    ]
    for asset in startup.FRONTEND_ASSETS:
        path = tmp_path / asset
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("built")

    steps.reset_mock()
    startup.main()
    assert [call[0] for call in steps.mock_calls] == ["start_server"]

    (tmp_path / startup.FRONTEND_ASSETS[0]).write_text("")
    steps.reset_mock()
    startup.main()
    assert [call[0] for call in steps.mock_calls] == [
        "check_frontend_prerequisites",
        "build_css",
        "start_server",
    ]
