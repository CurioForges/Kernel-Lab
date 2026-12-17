"""Observe the documented drain budget on connections that never voluntarily close."""
import select
import socket
import time

from scenarios.cases import managed_port_rolling

CASE = {
    "id": "managed_port_drain_budget", "title": "Original TCP streams drain within the rolling-update budget",
    "families": ["K03"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": [*managed_port_rolling.CASE["sources"], "scenarios/cases/managed_port_rolling.py"],
}


def run(lab):
    def observe(released_at, returned_at, existing, names, near_budget, fresh_after_close):
        # Retirement starts after Ready release and before control has returned.
        # The candidate timestamps are not assumed to equal either client timestamp.
        assert 0 <= returned_at - released_at <= 1.0
        near = released_at + 29.0
        time.sleep(max(0, near - time.monotonic()))
        near_budget()
        checked = time.monotonic()
        assert near <= checked < released_at + 30.0
        closed = {}
        pending = {existing[k][0]: k for k in names}
        # Include explicit observation allowance for background reaper/scheduler and client transport.
        upper = returned_at + 33.0
        while pending:
            readable, _, _ = select.select(list(pending), [], [], max(0, upper - time.monotonic()))
            assert readable, "old accepted sockets did not close within observation allowance"
            for sock in readable:
                name = pending.pop(sock)
                try:
                    assert sock.recv(1) == b"", "unexpected post-drain bytes"
                    outcome = "eof"
                except (ConnectionResetError, ConnectionAbortedError):
                    outcome = "reset"
                now = time.monotonic()
                assert checked <= now <= upper
                closed[name] = {"state": outcome, "observed_since_ready_gate_s": round(now - released_at, 3)}
        fresh_after_close()
        return {"last_old_echo_s": round(checked - released_at, 3), "retire_start_uncertainty_s":
                round(returned_at - released_at, 3), "observation_allowance_s": 3, "closed": closed}

    return managed_port_rolling.run(lab, verify_drain=observe)
