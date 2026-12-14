"""Pure contract verdicts for statement-abort samples; fixture validity is separate."""


def check_admission(reply, executed, live, pending, marker):
    # A successfully triggered abort must be observed before asserting durability.
    if marker not in str(reply):
        if reply.get('status') in ('sent', 'received', 'started', 'completed') or executed:
            raise AssertionError('durable request delivered/accepted despite armed outbox abort')
        raise RuntimeError('outbox abort diagnostic not observed; fault cutpoint unverified')
    assert reply.get('status') == 'execution_failed', reply
    assert not executed and live == 0 and pending == 0, (executed, live, pending)


def check_terminal(reply, executed, success_audit, marker):
    if reply.get('status') == 'completed':
        raise AssertionError('reported success despite armed terminal audit abort')
    if marker not in str(reply):
        raise RuntimeError('terminal abort diagnostic not observed; fault cutpoint unverified')
    assert reply.get('status') == 'execution_failed', reply
    assert len(executed) == 1 and success_audit == 0, (executed, success_audit)
