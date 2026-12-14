"""Two kernel processes must never own the same persistent database concurrently."""
import subprocess
import uuid
from oracles.ledger import snapshot
from scenarios.common import require

CASE = {'id': 'owner_lock', 'title': 'Single persistent database owner', 'families': ['A09'], 'scope': 'partial family sample', 'platforms': ['linux'], 'sources': ['controller/lab.py','scenarios/common.py','domains/python/probe.py','oracles/ledger.py']}


def run(lab):
    lab.attach('worker0')
    require(lab.echo('before-contender', 'store'), 'completed')
    alias = lab.root / 'alias.db'
    alias.symlink_to(lab.db)
    attempts = []
    for db in (lab.db, alias):
        p = subprocess.Popen([str(lab.args.kernel), '--headless', '--control-pipe', 'atl-lab-' + uuid.uuid4().hex[:20], '--control-token', lab.token, '--db', str(db), '--root', str(lab.root / 'objects')], cwd=lab.root, env=lab.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        try:
            out, _ = p.communicate(timeout=8)
        except subprocess.TimeoutExpired:
            p.kill()
            out, _ = p.communicate(timeout=5)
            attempts.append({'alias': db == alias, 'unexpected_alive': True, 'exit': p.returncode, 'output': out.decode(errors='replace').replace(lab.token, '[redacted]')})
            lab.save(lab.root / 'owner-attempts.json', attempts)
            raise AssertionError('contender remained alive instead of rejecting ownership')
        attempts.append({'alias': db == alias, 'exit': p.returncode, 'output': out.decode(errors='replace').replace(lab.token, '[redacted]')})
        lab.save(lab.root / 'owner-attempts.json', attempts)
        assert p.returncode > 0 and "cannot acquire exclusive kernel database owner" in attempts[-1]["output"], attempts
        assert lab.p.poll() is None and lab.ctl('ping')[0] == 0
    require(lab.echo('after-contenders', 'store'), 'completed')
    lab.kill('release database owner by SIGKILL')
    lab.start()
    lab.attach('worker0', 'restarted')
    rows = require(lab.call('worker0.read', 'Read', {}), 'completed')['data']['items']
    assert {r['record_id'] for r in rows} == {'before-contender', 'after-contenders'}, rows
    return {'rejections': attempts, 'recovered': 2, 'ledger': snapshot(lab.db)}
