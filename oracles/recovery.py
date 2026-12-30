"""Independent predicates for failed startup recovery and eventual convergence."""
import json


def unchanged(before,after):
    assert before['live'] and before['outbox'] and not before['audit'], 'invalid pre-recovery state'
    assert after==before, 'failed startup changed durable recovery state'


def recovered(after,executions,mid):
    assert not after['live'] and not after['outbox'], 'stale delivery survives recovery'
    assert len(after['audit'])==1 and after['audit'][0][0]=='execution_failed', 'wrong or duplicate terminal'
    d=json.loads(after['audit'][0][1]); assert d.get('error')=='kernel_restarted_with_inflight_delivery' and d.get('execution_outcome')=='unknown', d
    assert sum(x['message_id']==mid for x in executions)==1, 'old delivery re-executed or missing initial execution'
