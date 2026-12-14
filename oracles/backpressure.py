"""Independent workload, routing, stage and ledger checks."""
import collections
import hashlib

def check_paused(paused):
    # Durable rows are persisted on admission, not on transient-memory overflow.
    if paused['bytes']<=2*1024*1024 or paused['read_count']!=0:
        raise RuntimeError('durable backlog and pause not established')
    assert paused['probe_completed'], 'unrelated domain failed under load'


def check_pressure(n,size,paused,delivered,receipts,audit,snap):
    check_paused(paused)
    expected=[hashlib.sha256((f'{i:08d}|'+'x'*size)[:size].encode()).hexdigest() for i in range(n)]
    assert [r['index'] for r in delivered]==list(range(n)), 'lost, duplicated or reordered delivery'
    assert [r['sha256'] for r in delivered]==expected, 'payload corruption'
    ids=[r['message_id'] for r in delivered]
    assert len(set(ids))==n and all(ids), 'invalid identities'
    assert all(r['source']=='flood' and r['delivery']=='durable' for r in delivered), 'route or policy mismatch'
    by_seq=collections.defaultdict(list)
    for r in receipts:
        if r.get('frame_type')=='receipt': by_seq[r['seq']].append(r)
    assert set(by_seq)==set(range(2,n+2)), 'missing or foreign receipt'
    for i,mid in enumerate(ids):
        rows=by_seq[i+2]
        assert [r['status'] for r in rows]==['sent','received','started','completed'], rows
        assert all(r['message_id']==mid and r['target']=='slow.sink' and r['policy']=='durable' for r in rows), rows
        assert rows[-1]['data']=={'index':i,'sha256':expected[i]},rows[-1]
    assert collections.Counter(map(tuple,audit))==collections.Counter((mid,'completed') for mid in ids), 'audit mismatch'
    assert snap['integrity']==[('ok',)] and not snap['duplicate_terminal'] and snap['live']==snap['outbox']==0,snap
    return {'messages':n,'payload_bytes':n*size,'paused':paused,'ledger':snap}
