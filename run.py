import os
import signal
import subprocess
import sys

COMMAND = [
    sys.executable,
    "-m",
    "streamlit",
    "run",
    "frontend/app.py",
]


def _stop_process(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return

    try:
        process.terminate()
    except OSError:
        pass

    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def main() -> int:
    creationflags = (
        getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        if os.name == "nt"
        else 0
    )
    process = subprocess.Popen(COMMAND, creationflags=creationflags)

    try:
        return_code = process.wait()
    except KeyboardInterrupt:
        previous_handler = signal.signal(signal.SIGINT, signal.SIG_IGN)
        try:
            _stop_process(process)
        finally:
            signal.signal(signal.SIGINT, previous_handler)
        print("\nNeuroPlan остановлен")
        return 0

    if return_code:
        raise subprocess.CalledProcessError(return_code, COMMAND)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
