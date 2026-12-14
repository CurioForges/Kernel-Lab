"""Control-pipe authorization and reconnect on a real host."""
import json
import socket
import time
from oracles.ledger import snapshot
from scenarios.common import require

CASE = {'id': 'control_auth', 'title': 'Control pipe authorization and reconnect', 'families': ['K07'], 'scope': 'partial family sample', 'platforms': ['linux'], 'sources': ['controller/lab.py','scenarios/common.py','domains/python/probe.py','oracles/ledger.py']}


def run(lab):
    lab.attach('worker0')
    attempts = []
    def exchange(label, *frames):
        # The control endpoint serves one connection at a time. The prior CLI
        # connection can still be retiring. Retry only pre-response transport
        # contention for these read-only probes; never retry a protocol verdict.
        deadline = time.monotonic() + 3
        while True:
            replies = []
            try:
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
                    sock.settimeout(1)
                    sock.connect('/tmp/' + lab.pipe + '.sock')
                    with sock.makefile('rwb') as stream:
                        for frame in frames:
                            stream.write((json.dumps(frame) + '\n').encode())
                            stream.flush()
                            line = stream.readline()
                            if not line:
                                raise ConnectionResetError('EOF before response')
                            replies.append(json.loads(line))
                attempts.append({'probe': label, 'replies': replies})
                lab.save(lab.root / 'control-auth.json', attempts)
                return replies
            except (ConnectionRefusedError, ConnectionResetError, BrokenPipeError, FileNotFoundError) as exc:
                attempts.append({'probe': label, 'transport_contention': type(exc).__name__, 'replies': replies})
                lab.save(lab.root / 'control-auth.json', attempts)
                if replies or time.monotonic() >= deadline:
                    raise
                time.sleep(.05)
    no_hello = exchange('no-hello', {'id': 1, 'op': 'list'})[0]
    wrong = exchange('wrong-token', {'id': 2, 'op': 'hello', 'token': 'deliberately-invalid'})[0]
    valid, listing = exchange('valid-token', {'id': 3, 'op': 'hello', 'token': lab.token}, {'id': 4, 'op': 'list'})
    assert no_hello.get('error') == wrong.get('error') == 'unauthorized'
    assert valid['ok'] and listing['ok'] and {d['domain_id'] for d in listing['data']['domains']} == {'worker0'}
    require(lab.echo('after-reconnect'), 'completed')
    return {'unauthenticated': no_hello['error'], 'wrong_token': wrong['error'], 'authorized': valid['ok'], 'domain_count': len(listing['data']['domains']), 'transport_contention': sum('transport_contention' in a for a in attempts), 'ledger': snapshot(lab.db)}
