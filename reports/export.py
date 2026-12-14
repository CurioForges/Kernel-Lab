"""Publish an isolated run as immutable, content-addressed audit evidence.
Only synthetic laboratory runs are supported. Review the exported files before committing.
"""
import argparse
import hashlib
import json
import re
import sqlite3
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HEX = re.compile(r'[0-9a-f]{64}')
NAME = re.compile(r'[a-z0-9][a-z0-9_-]{0,95}')
STATUSES = {'PASS', 'FAIL', 'INFRA_ERROR'}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(data):
    return (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode()


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def safe_file(root, path):
    p = (root / path).resolve()
    if Path(path).is_absolute() or not p.is_relative_to(root.resolve()) or not p.is_file():
        raise ValueError(f'invalid file: {path}')
    return p


def snapshot_sources(source_root, store, hashes):
    for path, expected in hashes.items():
        if not HEX.fullmatch(expected):
            raise ValueError('invalid source digest')
        data = safe_file(source_root, path).read_bytes()
        if digest(data) != expected:
            raise ValueError(f'source changed since run: {path}')
        dest = store / (expected + '.txt')
        if dest.exists() and dest.read_bytes() != data:
            raise ValueError(f'corrupt content-addressed source: {dest}')
        dest.write_bytes(data)


def evidence(case_dir, result, dest):
    # Explicit allowlist. No raw environment, tokens, arbitrary files, SDK,
    # object contents, production data, or mutable SQLite/WAL copies.
    files = {'result.json': encode(result)}
    for p in sorted(case_dir.iterdir()):
        if not p.is_file() or p.is_symlink():
            continue
        if (p.name in {'client.jsonl','faults.jsonl','kernel.log','interrupted-call.log','before-crash.json','recovery-checks.json','control-auth.json','owner-attempts.json'}
                or p.name.endswith(('-executions.jsonl','-receipts.jsonl'))):
            data = p.read_bytes()
            # Reject potential secret-bearing command/environment dumps. Synthetic
            # protocol outputs are otherwise preserved byte-for-byte.
            if re.search(rb'(?i)(--control-token|ATELIER_CONTROL_TOKEN|"token"\s*:)', data):
                raise ValueError(f'review possible credential in {p}')
            files[p.name] = data
    db = case_dir / 'ledger.db'
    if db.is_file() and not db.is_symlink():
        try:
            with sqlite3.connect(db.resolve().as_uri() + '?mode=ro', uri=True, timeout=5) as conn:
                conn.row_factory = sqlite3.Row
                conn.execute('BEGIN')
                tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                queries = {t: f'SELECT * FROM "{t}"' for t in ('audit','messages','kernel_outbox') if t in tables}
                for t in sorted(tables):
                    if re.fullmatch(r'store_[A-Za-z0-9_]+',t):
                        queries[t] = f'SELECT * FROM "{t}"'
                extracts = {t: [dict(r) for r in conn.execute(q)] for t,q in queries.items()}
                files['ledger-extract.json'] = encode({'method':'read-only SQL extract at export time; not a raw database backup', 'integrity':[list(r) for r in conn.execute('PRAGMA integrity_check')], 'queries':queries,'tables':extracts})
        except (sqlite3.Error, TypeError) as exc:
            files['ledger-extract-error.json'] = encode({'error':str(exc)})
    index = {name:{'sha256':digest(data),'bytes':len(data)} for name,data in sorted(files.items())}
    files['index.json'] = encode(index)
    with zipfile.ZipFile(dest,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for name,data in sorted(files.items()):
            z.writestr(name,data)
    return {'file':dest.name,'sha256':digest(dest.read_bytes()),'bytes':dest.stat().st_size,'members':index}


def export_run(run, target, ident, source_root=ROOT, interrupted=False, note=''):
    if not NAME.fullmatch(ident):
        raise ValueError('invalid run id')
    manifest = read(run/'manifest.json')
    source_store = target/'sources'
    source_store.mkdir(parents=True,exist_ok=True)
    reportdir = target/'published'/ident
    if reportdir.exists():
        raise FileExistsError(f'published run is immutable: {ident}')
    selected = manifest['selected']
    if len(selected)!=len(set(selected)) or not all(NAME.fullmatch(x) for x in selected):
        raise ValueError('invalid selected cases')
    journal = [json.loads(x) for x in (run/'results.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()]
    summary = read(run/'summary.json') if (run/'summary.json').is_file() else None
    if summary is None and not interrupted:
        raise ValueError('missing final summary; explicitly declare interrupted run')
    if summary is not None and (interrupted or summary['results'] != journal or {r['case'] for r in journal}!=set(selected)):
        raise ValueError('summary/journal mismatch or inconsistent completion')
    if len({r['case'] for r in journal})!=len(journal) or any(r['case'] not in selected or r['status'] not in STATUSES for r in journal):
        raise ValueError('invalid result journal')
    for r in journal:
        snapshot_sources(source_root,source_store,manifest['case_sources'][r['case']])
    reportdir.mkdir(parents=True)
    try:
        samples=[]
        for r in journal:
            case=r['case']
            ev=evidence(run/case,r,reportdir/(case+'.zip'))
            samples.append(dict(r, source_hashes=manifest['case_sources'][case], archive=ev))
        report={'schema':1,'id':ident,'recorded_at':datetime.now(timezone.utc).isoformat(),
                'started_at':manifest['started_at'],'finished_at':summary.get('finished_at') if summary else None,
                'state':'COMPLETED' if summary else 'INTERRUPTED','qualification':'NOT_QUALIFIED',
                'note':note,'manifest':manifest,'samples':samples,
                'publication_scope':'Synthetic run. Exact selected log/receipt/fault files, read-only SQL extract, result JSON and hashed test sources. Raw DB/WAL, env and object payloads excluded. Export is not an independent third-party attestation.'}
        (reportdir/'report.json').write_bytes(encode(report))
        return report
    except Exception:
        import shutil
        shutil.rmtree(reportdir)
        raise


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',type=Path,required=True);p.add_argument('--id',required=True)
    p.add_argument('--source-root',type=Path,default=ROOT);p.add_argument('--interrupted',action='store_true')
    p.add_argument('--note',default='');a=p.parse_args()
    r=export_run(a.run.resolve(),ROOT/'reports',a.id,a.source_root.resolve(),a.interrupted,a.note)
    print(r['id'],r['state'],[(x['case'],x['status']) for x in r['samples']])
