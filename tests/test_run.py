import subprocess
import sys

import run


class FakeProcess:
    def __init__(self, wait_results, return_code=0):
        self.wait_results = iter(wait_results)
        self.return_code = return_code
        self.terminated = False
        self.killed = False
        self.wait_timeouts = []

    def wait(self, timeout=None):
        self.wait_timeouts.append(timeout)
        result = next(self.wait_results)
        if isinstance(result, BaseException):
            raise result
        return result

    def poll(self):
        return (
            None
            if not self.terminated and not self.killed
            else self.return_code
        )

    def terminate(self):
        self.terminated = True

    def kill(self):
        self.killed = True


def test_main_stops_child_and_handles_ctrl_c(monkeypatch, capsys):
    process = FakeProcess([KeyboardInterrupt(), 0])
    popen_calls = []

    def fake_popen(command, creationflags):
        popen_calls.append((command, creationflags))
        return process

    monkeypatch.setattr(run.subprocess, "Popen", fake_popen)

    assert run.main() == 0
    assert process.terminated
    assert process.wait_timeouts == [None, 5]
    assert "NeuroPlan остановлен" in capsys.readouterr().out
    if run.os.name == "nt":
        assert popen_calls[0][1] == subprocess.CREATE_NEW_PROCESS_GROUP


def test_main_kills_child_if_terminate_times_out(monkeypatch):
    process = FakeProcess(
        [KeyboardInterrupt(), subprocess.TimeoutExpired("streamlit", 5), 0]
    )
    monkeypatch.setattr(
        run.subprocess, "Popen", lambda *_args, **_kwargs: process
    )

    assert run.main() == 0
    assert process.terminated
    assert process.killed


def test_stop_process_reaps_real_child_process():
    creationflags = (
        getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        if run.os.name == "nt"
        else 0
    )
    child = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(60)"],
        creationflags=creationflags,
    )
    run._stop_process(child)

    assert child.poll() is not None
