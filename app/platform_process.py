"""Cross-platform subprocess execution with concurrent pipe draining."""
from __future__ import annotations

import os
import queue
import subprocess
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path


def run_process(
    command: Sequence[str],
    *,
    cwd: str | Path | None = None,
    timeout: float | None = None,
    stdout_callback: Callable[[str], None] | None = None,
    env: Mapping[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run a command with UTF-8 text pipes, a wall-clock timeout, and reaping.

    Separate reader threads continuously drain stdout and stderr. Callback
    delivery remains on the caller thread and is limited to complete stdout
    lines with their line endings removed.
    """
    args = [str(part) for part in command]
    process_env = dict(os.environ if env is None else env)
    process_env.setdefault("PYTHONIOENCODING", "utf-8")
    process = subprocess.Popen(
        args,
        cwd=str(cwd) if cwd is not None else None,
        env=process_env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
    assert process.stdout is not None
    assert process.stderr is not None

    events: queue.Queue[tuple[str, str | None]] = queue.Queue()
    stdout_lines: list[str] = []
    stderr_lines: list[str] = []

    def drain(name: str, stream, sink: list[str]) -> None:
        try:
            for line in stream:
                sink.append(line)
                events.put((name, line))
        finally:
            stream.close()
            events.put((name, None))

    threads = [
        threading.Thread(
            target=drain,
            args=("stdout", process.stdout, stdout_lines),
            daemon=True,
        ),
        threading.Thread(
            target=drain,
            args=("stderr", process.stderr, stderr_lines),
            daemon=True,
        ),
    ]
    for thread in threads:
        thread.start()

    deadline = None if timeout is None else time.monotonic() + timeout
    closed_streams: set[str] = set()
    timed_out = False
    caught: BaseException | None = None
    try:
        while len(closed_streams) < 2 or process.poll() is None:
            if deadline is not None and process.poll() is None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    timed_out = True
                    break
                event_timeout = min(0.05, remaining)
            else:
                event_timeout = 0.05
            try:
                stream_name, line = events.get(timeout=event_timeout)
            except queue.Empty:
                continue
            if line is None:
                closed_streams.add(stream_name)
            elif stream_name == "stdout" and stdout_callback is not None:
                stdout_callback(line.rstrip("\r\n"))
    except BaseException as exc:
        caught = exc
    finally:
        if timed_out or caught is not None:
            if process.poll() is None:
                process.kill()
            process.wait()
        elif process.poll() is None:
            process.wait()
        for thread in threads:
            thread.join(timeout=5)
        if not process.stdout.closed:
            process.stdout.close()
        if not process.stderr.closed:
            process.stderr.close()

    stdout = "".join(stdout_lines)
    stderr = "".join(stderr_lines)
    if timed_out:
        assert timeout is not None
        raise subprocess.TimeoutExpired(
            cmd=args,
            timeout=timeout,
            output=stdout,
            stderr=stderr,
        )
    if caught is not None:
        raise caught
    return subprocess.CompletedProcess(args, process.returncode, stdout, stderr)
