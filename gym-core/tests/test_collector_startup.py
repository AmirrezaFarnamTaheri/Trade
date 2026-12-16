"""Windows launchers retain a canonical data root and the curated 40-market default."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.skipif(sys.platform != "win32" or shutil.which("uv") is None, reason="Windows scheduled-task tools")
def test_collector_task_uses_explicit_data_root_and_curated_market_default(tmp_path):
    repo = Path(__file__).resolve().parents[2]
    data = tmp_path / "observed data"
    result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-File",
                             str(repo / "scripts/windows/Install-Collector.ps1"),
                             "-DataDirectory", str(data), "-WhatIf"], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert str(data) in result.stdout
    assert "--depth-levels 5" in result.stdout
    assert "--watch " in result.stdout and "USDTTMN,BTCTMN," in result.stdout and "COPXONUSDT" in result.stdout
    assert "-I -B -m gym.cli" in result.stdout
    assert ".venv\\Scripts\\pythonw.exe" in result.stdout
    assert "--data" in result.stdout and "--assets all" not in result.stdout


@pytest.mark.skipif(sys.platform != "win32" or shutil.which("uv") is None, reason="Windows scheduled-task tools")
def test_workspace_preview_does_not_start_a_process_or_create_a_link(tmp_path):
    repo = Path(__file__).resolve().parents[2]
    data = tmp_path / "observed data"
    result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-File",
                             str(repo / "scripts/windows/Start-Workspace.ps1"),
                             "-DataDirectory", str(data), "-WhatIf"], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert "--watch " in result.stdout and "Start paper scheduler" in result.stdout
    assert not data.exists()


def test_write_link_file_writes_expected_text_and_mode(tmp_path):
    import os
    import stat

    from gym.commands.daemon import _write_link_file

    link = tmp_path / "nested" / "link.txt"
    _write_link_file(link, "http://127.0.0.1:8765/#t=tok\n")
    assert link.read_text("utf-8") == "http://127.0.0.1:8765/#t=tok\n"
    if os.name != "nt":
        assert stat.S_IMODE(link.stat().st_mode) == 0o600
