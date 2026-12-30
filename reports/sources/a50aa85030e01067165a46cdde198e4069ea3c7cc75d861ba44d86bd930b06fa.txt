"""Check a known-started delivery terminated by an observed target exit."""
import json


def check_target_exit(mid, reply, audit, executed, live, outbox):
    assert reply.get('message_id') == mid and reply.get('status') == 'execution_failed', reply
    assert reply.get('data', {}).get('execution_outcome') == 'unknown', reply
    assert len(audit) == 1 and audit[0][0] == 'execution_failed', audit
    assert json.loads(audit[0][1]).get('execution_outcome') == 'unknown', audit
    assert len(executed) == 1 and executed[0]['message_id'] == mid, executed
    assert not live and outbox == 0, (live, outbox)
