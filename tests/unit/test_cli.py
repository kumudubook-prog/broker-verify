import subprocess
import sys

def test_cli_version():
    result = subprocess.run([sys.executable, "-m", "bv.cli", "version"], capture_output=True, text=True)
    assert result.returncode == 0
    assert "broker-verify" in result.stdout

def test_cli_help():
    result = subprocess.run([sys.executable, "-m", "bv.cli", "--help"], capture_output=True, text=True)
    assert result.returncode == 0
    assert "broker-verify" in result.stdout
