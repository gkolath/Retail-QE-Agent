import re
import signal
import subprocess
import sys
import urllib.request

from retail_qe.cli import main


def test_store_command_keeps_the_same_buggy_store_running():
    p = subprocess.Popen([sys.executable, "-m", "retail_qe.cli", "store", "--port", "0", "--defects", "slow"],
                         stdout=subprocess.PIPE, text=True,
                         # a shell background job ignores Ctrl+C, and children inherit that
                         preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))
    try:
        url = re.search(r"http://127\.0\.0\.1:\d+", p.stdout.readline())[0]
        assert urllib.request.urlopen(f"{url}/rules.json", timeout=5).status == 200
        p.send_signal(signal.SIGINT)
        assert p.wait(5) == 0
    finally:
        p.kill()


def test_unknown_bug_is_refused(capsys):
    assert main(["store", "--defects", "nope"]) == 2
    assert "nope" in capsys.readouterr().err
