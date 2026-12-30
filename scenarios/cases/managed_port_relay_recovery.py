"""Exercise one isolated owned TCP relay's exit and fresh-client recovery."""
from contextlib import contextmanager
import ctypes
import os
from pathlib import Path
import signal
import socket
import sys
import time

from scenarios.cases.managed_port_topology_not_health import CASE as TOPOLOGY_CASE, run as run_topology

CASE = {
    **TOPOLOGY_CASE,
    "id": "managed_port_relay_recovery",
    "title": "An owned managed relay recovers without replacing the healthy backend",
    "sources": [*TOPOLOGY_CASE["sources"], "scenarios/cases/managed_port_topology_not_health.py"],
}

RECOVERY_SECONDS = 8.0


@contextmanager
def termination_handle(pid):
    """Bind the operation to a native process object, never a reusable raw PID."""
    if sys.platform == "linux":
        fd = os.pidfd_open(pid)
        try:
            yield "SIGKILL", lambda: signal.pidfd_send_signal(fd, signal.SIGKILL)
        finally:
            os.close(fd)
        return
    if sys.platform != "win32":
        raise RuntimeError("This fixture requires native Linux or Windows")
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    open_process = kernel32.OpenProcess
    open_process.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    open_process.restype = wintypes.HANDLE
    terminate = kernel32.TerminateProcess
    terminate.argtypes = [wintypes.HANDLE, wintypes.UINT]
    terminate.restype = wintypes.BOOL
    close = kernel32.CloseHandle
    close.argtypes = [wintypes.HANDLE]
    close.restype = wintypes.BOOL
    handle = open_process(0x0001, False, pid)  # PROCESS_TERMINATE only
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())

    def abort():
        if not terminate(handle, 1):
            raise ctypes.WinError(ctypes.get_last_error())

    try:
        yield "TerminateProcess", abort
    finally:
        close(handle)


def recovery(lab, host, public, topology, original, send, receive, positive):
    import psutil  # host observation dependency; the isolated SDK venv is unchanged

    if lab.p is None or lab.p.poll() is not None or host != "127.0.0.1":
        raise RuntimeError("No live owned loopback-only lab kernel")
    kernel = psutil.Process(lab.p.pid)
    kernel_birth = kernel.create_time()
    executable = Path(lab.args.kernel).resolve(strict=True)

    def owned_children():
        if lab.p.poll() is not None or psutil.Process(kernel.pid).create_time() != kernel_birth:
            raise RuntimeError("The original lab kernel is no longer running")
        rows = {}
        for child in kernel.children():
            try:
                argv = child.cmdline()
                if len(argv) != 3 or argv[1] != "--port-relay" or not Path(child.exe()).samefile(executable):
                    continue
                if child.ppid() != kernel.pid:
                    continue
                labels = [k for k, p in public.items() if argv[2] == f"{host}:{p}"]
                if len(labels) != 1:
                    continue
                if labels[0] in rows:
                    raise RuntimeError("More than one owned relay matches a lab endpoint")
                rows[labels[0]] = (child.pid, child.create_time())
            except (psutil.NoSuchProcess, ProcessLookupError, FileNotFoundError):
                continue
        return rows

    before = owned_children()
    if set(before) != set(public) or before["primary"][0] == original[0]:
        raise RuntimeError("Owned relay identity not independently confirmed")
    payload = b"lab-established-stream" + bytes(range(256))
    with socket.create_connection((host, public["primary"]), timeout=3) as held:
        send(held, payload)
        receive(held, "primary", payload)
        with termination_handle(before["primary"][0]) as (method, terminate):
            if owned_children() != before:
                raise RuntimeError("Relay ownership or identity changed after acquiring process handle")
            started = time.monotonic()
            terminate()
        if time.monotonic() - started >= RECOVERY_SECONDS:
            raise AssertionError("No time remains in the predefined recovery envelope")
        held.settimeout(2)
        try:
            assert held.recv(1) == b"", "terminated relay left unexpected bytes"
            disconnect = "eof"
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            disconnect = "reset"

    def fresh():
        expected = b"lab-recovered-fresh-connection" + bytes(range(255, -1, -1))
        budget = min(.5, max(.01, started + RECOVERY_SECONDS - time.monotonic()))
        with socket.create_connection((host, public["primary"]), timeout=budget) as sock:
            send(sock, expected)
            receive(sock, "primary", expected)

    polls = 0
    while time.monotonic() - started < RECOVERY_SECONDS:
        after = owned_children()
        if after.get("secondary") != before["secondary"]:
            raise AssertionError("Unfaulted relay identity changed")
        current = after.get("primary")
        if current and current[0] != before["primary"][0]:
            polls += 1
            try:
                fresh()
            except (ConnectionRefusedError, ConnectionAbortedError, ConnectionResetError,
                    BrokenPipeError, EOFError, TimeoutError):
                pass
            else:
                measured = time.monotonic() - started
                assert measured < RECOVERY_SECONDS
                assert owned_children() == after and topology() == original
                positive("secondary", "unfaulted-recovery-control")
                return {"termination": method, "old_relay_pid": before["primary"][0],
                        "replacement_relay_pid": current[0], "unfaulted_relay_pid": after["secondary"][0],
                        "same_backend_pid_instance_and_mapping": True,
                        "fresh_application_bytes_verified": True, "established_connection": disconnect,
                        "recovery_ms": round(measured * 1000, 1), "envelope_ms": int(RECOVERY_SECONDS * 1000),
                        "replacement_probe_attempts": polls, "host_observer_version": psutil.__version__}
        time.sleep(.05)
    raise AssertionError("Fresh application bytes did not recover within the predefined envelope")


def run(lab):
    return run_topology(lab, relay_recovery=recovery)
