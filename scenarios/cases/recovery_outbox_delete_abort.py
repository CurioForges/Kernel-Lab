"""Abort the outbox delete after startup recovery processes a real Started delivery."""

import sqlite3
from contextlib import closing

from oracles.ledger import executions, snapshot
from oracles.recovery import recovered, unchanged
from scenarios.common import require
from scenarios.terminal_delete_fixture import abort_owned_kernel
from scenarios.recovery_fixture import crash_started, rejected_start, state

CASE = {
    'id': 'recovery_outbox_delete_abort',
    'title': 'Rollback startup recovery when its durable-outbox DELETE aborts',
    'families': ['D09'],
    'scope': 'partial family sample',
    'platforms': ['linux','windows'],
    'sources': ['controller/lab.py', 'domains/python/probe.py', 'scenarios/common.py',
                'scenarios/recovery_fixture.py', 'oracles/ledger.py', 'oracles/recovery.py', 'scenarios/terminal_delete_fixture.py', 'oracles/transaction_fault.py'],
}


def run(lab):
    mid, _ = crash_started(lab, terminate=abort_owned_kernel)
    before = state(lab.db, mid)
    marker = 'lab_recovery_outbox_delete_abort'
    with closing(sqlite3.connect(lab.db, timeout=5)) as conn:
        conn.execute("""
            CREATE TRIGGER lab_recovery_outbox_delete_abort
            BEFORE DELETE ON kernel_outbox WHEN OLD.delivery_id IS NOT NULL
            BEGIN SELECT RAISE(ABORT, 'lab_recovery_outbox_delete_abort'); END
        """)
        conn.commit()
        try:
            failure = rejected_start(lab, marker)
            after_failure = state(lab.db, mid)
            lab.save(lab.root / 'recovery-checks.json',
                     {'before': before, 'after_rejected_start': after_failure, 'failed_start': failure})
            unchanged(before, after_failure)
        finally:
            conn.execute('DROP TRIGGER lab_recovery_outbox_delete_abort')
            conn.commit()

    checks = []
    for i in range(2):
        lab.start()
        lab.attach('worker0', f'recovered-{i}')
        require(lab.echo(f'fresh-{i}'), 'completed')
        after = state(lab.db, mid)
        recovered(after, executions(lab.root), mid)
        ledger = snapshot(lab.db)
        assert ledger['integrity'] == [('ok',)] and ledger['live'] == ledger['outbox'] == 0, ledger
        assert not ledger['duplicate_terminal'], ledger
        checks.append({'restart': i + 1, 'record': after, 'ledger': ledger})
        if i == 0:
            abort_owned_kernel(lab, 'verify committed recovery survives another startup')
    assert checks[0]['record'] == checks[1]['record'], checks
    return {'fault': 'SQLite recovery durable outbox DELETE abort', 'message_id': mid,
            'failed_start': failure, 'rollback_preserved': before == after_failure,
            'recovery_checks': checks}
