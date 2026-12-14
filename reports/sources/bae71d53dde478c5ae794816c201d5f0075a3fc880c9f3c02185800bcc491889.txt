"""Raw protocol driver: bypass SDK deduplication only inside an isolated test domain."""
import json
import os
import socket
import sys
import time
from pathlib import Path

root = Path(sys.argv[1])
TERMINAL = {'completed', 'execution_failed', 'target_invalid', 'contract_invalid', 'response_contract_invalid'}


def exchange(writer, reader, frame, count, label):
    writer.sendall((json.dumps(frame) + '\n').encode())
    receipts = []
    for _ in range(64):
        line = reader.readline()
        if not line:
            raise EOFError('wire input closed')
        row = json.loads(line)
        receipts.append(row)
        if sum(r.get('status') in TERMINAL and r.get('seq') == frame['seq'] for r in receipts) >= count:
            break
    else:
        raise RuntimeError('terminal receipt count not reached')
    with (root / 'wire-receipts.jsonl').open('a', encoding='utf-8') as f:
        f.write(json.dumps({'label': label, 'request': frame, 'receipts': receipts}) + '\n')
        f.flush()
        os.fsync(f.fileno())
    return receipts


def main():
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as inp, socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as out:
        for sock, key in ((inp, 'ATELIER_IPC_IN'), (out, 'ATELIER_IPC_OUT')):
            sock.settimeout(10)
            sock.connect(os.environ[key])
        with inp.makefile('rb') as reader:
            noop = {'name': 'noop', 'purpose': 'wire fixture registration', 'version': 1,
                    'messages': [{'message_type': 'Noop', 'params_schema': {'const': {}}, 'data_schema': {'const': {}}, 'result_schema': {'const': {}}, 'example': {'params': {}, 'data': {}, 'result': {}}}]}
            r = exchange(out, reader, {'frame_type': 'send', 'seq': 1, 'targets': ['kernel.registry'], 'message_type': 'RegisterHandlers', 'params': {'handlers': [noop]}, 'data': {}}, 1, 'register')
            if r[-1].get('status') != 'completed':
                raise RuntimeError('raw registration failed')
            for plan in json.loads((root / 'wire-plan.json').read_text()):
                exchange(out, reader, plan['frame'], plan['count'], plan['label'])
            (root / 'wire-done').write_text('complete')
            # Keep this generation alive for the controller to inspect its results.
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                time.sleep(.1)


if __name__ == '__main__':
    main()
