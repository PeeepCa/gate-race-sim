import subprocess


def run(option):
    return subprocess.run(["gate-race", option], capture_output=True, text=True)


def test_version():
    result = run("--version")
    assert (result.returncode, result.stdout) == (0, "0.1.0\n")


def test_help():
    result = run("--help")
    assert result.returncode == 0
    assert "--version" in result.stdout
