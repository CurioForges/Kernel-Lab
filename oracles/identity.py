"""Independent expected identity and persistence checks for raw-wire samples."""
from collections import Counter

TERMINAL = {'completed', 'execution_failed', 'target_invalid', 'contract_invalid', 'response_contract_invalid'}


def terminals(exchange):
    seq = exchange['request']['seq']
    rows = [r for r in exchange['receipts'] if r.get('seq') == seq and r.get('status') in TERMINAL]
    assert len(rows) == len({r['target'] for r in rows}), rows
    assert all(r.get('message_id') and r.get('logical_id') for r in rows), rows
    return {r['target']: r for r in rows}


def check_identity(exchanges, executions, audit):
    rows = {e['label']: terminals(e) for e in exchanges if e['label'] != 'register'}
    assert set(rows) == {'fanout', 'duplicate', 'volatile', 'volatile_repeat', 'ephemeral', 'ephemeral_repeat', 'zero', 'zero_repeat'}, rows.keys()
    expected = {'worker0.echo': 'completed', 'worker1.echo': 'completed', 'absent.echo': 'target_invalid'}
    fan = rows['fanout']
    assert {k:v['status'] for k,v in fan.items()} == expected, fan
    assert len({v['logical_id'] for v in fan.values()}) == 1 and len({v['message_id'] for v in fan.values()}) == 3, fan
    for key in ('fanout', 'duplicate'):
        assert {k:(v['message_id'],v['logical_id'],v['status']) for k,v in rows[key].items()} == {k:(v['message_id'],v['logical_id'],v['status']) for k,v in fan.items()}, rows[key]
    singles = {}
    for key in ('volatile','volatile_repeat','ephemeral','ephemeral_repeat','zero','zero_repeat'):
        assert set(rows[key]) == {'worker0.echo'}, rows[key]
        r = rows[key]['worker0.echo']
        assert r['status'] == 'completed', r
        singles[key] = r['message_id']
    assert singles['volatile'] == singles['volatile_repeat'], singles
    assert singles['ephemeral'] != singles['ephemeral_repeat'] and singles['zero'] != singles['zero_repeat'], singles
    unique=[*fan.values(),*(rows[k]['worker0.echo'] for k in ('volatile','ephemeral','ephemeral_repeat','zero','zero_repeat'))]
    assert len({r['message_id'] for r in unique})==8, unique
    assert len({r['logical_id'] for r in unique})==6, unique
    expected_calls = [('fan','worker0',fan['worker0.echo']['message_id']),('fan','worker1',fan['worker1.echo']['message_id']),('vol','worker0',singles['volatile']),('eph','worker0',singles['ephemeral']),('eph','worker0',singles['ephemeral_repeat']),('zero','worker0',singles['zero']),('zero','worker0',singles['zero_repeat'])]
    assert Counter((x['id'],x['role'],x['message_id']) for x in executions) == Counter(expected_calls), executions
    durable = {v['message_id']:v['status'] for v in fan.values()} | {singles['zero']:'completed', singles['zero_repeat']:'completed'}
    assert Counter(audit) == Counter(durable.items()), audit
    return {'unique_durable_children':len(durable),'actual_executions':len(executions),'volatile_replayed':True,'ephemeral_new_after_terminal':True,'zero_seq_new':True}
