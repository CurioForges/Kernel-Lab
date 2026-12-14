"""Static public reliability evidence browser. All inputs are checked-in and offline."""
import argparse
import html
import json
import shutil
import sys
import zipfile
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scenarios.registry import discover
from reports.export import digest, read, NAME, HEX, STATUSES

REPO = 'https://github.com/CurioForges/Kernel-Lab'
KERNEL = 'https://github.com/CurioForges/Kernel'


def esc(x):
    return html.escape(str(x), quote=True)


def link(url, text):
    return f'<a href="{esc(url)}">{esc(text)}</a>'


def badge(status):
    return f'<span class="status {esc(status.lower())}">{esc(status.replace("_", " "))}</span>'


def timestamp(x):
    t = datetime.fromisoformat(x)
    if t.tzinfo is None:
        raise ValueError('timestamp needs timezone')
    return t


def load_reports(root):
    out=[]
    for path in sorted((root/'reports/published').glob('*/report.json')):
        r=read(path)
        if r['id']!=path.parent.name or not NAME.fullmatch(r['id']) or r['schema']!=1 or r['qualification']!='NOT_QUALIFIED':
            raise ValueError(f'invalid report: {path}')
        if r['state'] not in ('COMPLETED','INTERRUPTED') or (r['state']=='COMPLETED') != bool(r['finished_at']):
            raise ValueError('invalid completion state')
        timestamp(r['recorded_at']); timestamp(r['started_at'])
        if r['finished_at'] and timestamp(r['finished_at']) < timestamp(r['started_at']):
            raise ValueError('finish before start')
        m=r['manifest']; selected=m['selected']
        if not all(HEX.fullmatch(m[k]) for k in ('kernel_sha256','wheel_sha256')) or len(m['build_sha_declared'])!=40 or any(c not in '0123456789abcdefABCDEF' for c in m['build_sha_declared']):
            raise ValueError('invalid tested artifact identity')
        if len(selected)!=len(set(selected)) or any(not NAME.fullmatch(c) for c in selected):
            raise ValueError('invalid selection')
        seen=set()
        for s in r['samples']:
            name=s['case']; a=s['archive']
            if name in seen or name not in selected or s['status'] not in STATUSES or s['scope']!='partial family sample' or a['file']!=name+'.zip':
                raise ValueError(f'invalid sample: {name}')
            seen.add(name)
            if s['source_hashes']!=m['case_sources'][name] or not s['source_hashes']:
                raise ValueError('source manifest mismatch')
            for h in s['source_hashes'].values():
                if not HEX.fullmatch(h) or digest((root/'reports/sources'/f'{h}.txt').read_bytes())!=h:
                    raise ValueError('missing or changed tested source')
            z=path.parent/a['file']
            if digest(z.read_bytes())!=a['sha256'] or z.stat().st_size!=a['bytes']:
                raise ValueError('archive digest mismatch')
            with zipfile.ZipFile(z) as f:
                if set(f.namelist())!=set(a['members'])|{'index.json'} or len(f.namelist())!=len(set(f.namelist())) or json.loads(f.read('index.json'))!=a['members']:
                    raise ValueError('archive index mismatch')
                for n,meta in a['members'].items():
                    b=f.read(n)
                    if digest(b)!=meta['sha256'] or len(b)!=meta['bytes']:
                        raise ValueError('archive member mismatch')
                raw=json.loads(f.read('result.json'))
                if raw!={k:v for k,v in s.items() if k not in ('archive','source_hashes')}:
                    raise ValueError('published verdict differs from raw result')
        if r['state']=='COMPLETED' and seen!=set(selected):
            raise ValueError('completed report missing result')
        out.append(r)
    return sorted(out,key=lambda r:(timestamp(r['started_at']),r['id']),reverse=True)


def build_key(r):
    m=r['manifest']
    return (m['build_sha_declared'],m['kernel_sha256'],m['wheel_sha256'],m['platform'],m['python'])


def current_results(cases, reports):
    # Latest tested artifact/environment. Do not carry a verdict across a
    # binary, SDK, environment or changed source. Keep incomplete runs visible.
    if not reports:
        return {}, None
    newest=reports[0]; selected={}
    for r in reports:
        if build_key(r)!=build_key(newest):
            continue
        for s in r['samples']:
            name=s['case']
            if name in cases and name not in selected and s['source_hashes']==cases[name]['source_hashes']:
                selected[name]=(r,s)
    return selected,newest


def exact_sources(sample, prefix):
    return ' · '.join(link(prefix+f'sources/{h}.txt',path) for path,h in sample['source_hashes'].items())


def evidence_details(r,s,prefix):
    archive=prefix+f"runs/{r['id']}/{s['archive']['file']}"
    content={k:v for k,v in s.items() if k not in ('source_hashes','archive')}
    members=''.join(f'<li>{esc(n)} <small>{v["bytes"]:,} bytes · <code>{esc(v["sha256"])}</code></small></li>' for n,v in s['archive']['members'].items())
    return (f'<p>{link(archive,"Download evidence ZIP")} · {link(prefix+f"runs/{r["id"]}/report.json","Machine-readable report")}</p>'
            f'<p class="muted">Archive SHA-256 <code>{esc(s["archive"]["sha256"])}</code></p>'
            f'<details><summary>Observed result and diagnostics</summary><pre>{esc(json.dumps(content,ensure_ascii=False,indent=2))}</pre></details>'
            f'<details><summary>Exact executed sources (content-addressed)</summary><p>{exact_sources(s,prefix)}</p></details>'
            f'<details><summary>Evidence file checksums</summary><ul class="members">{members}</ul></details>')


STYLE='''
:root{color-scheme:light dark;--bg:#f7f8fa;--panel:#fff;--ink:#152333;--muted:#586779;--line:#dbe2e9;--accent:#126887;--pass:#176c43;--fail:#a32635;--warn:#8a5b08}
@media(prefers-color-scheme:dark){:root{--bg:#10171f;--panel:#18222c;--ink:#edf3f7;--muted:#abb9c8;--line:#354451;--accent:#76c5e0;--pass:#85d7ab;--fail:#ff9aa5;--warn:#f3c777}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.65 system-ui,-apple-system,sans-serif}main{max-width:1160px;margin:auto;padding:30px 22px 60px}a{color:var(--accent);text-underline-offset:3px}header{border-bottom:1px solid var(--line);padding-bottom:25px;margin-bottom:24px}.eyebrow{font:600 12px/1.3 monospace;letter-spacing:2px;text-transform:uppercase;color:var(--accent)}h1{font-size:clamp(30px,5vw,48px);letter-spacing:-1.6px;line-height:1.1;margin:14px 0}h2{font-size:23px;letter-spacing:-.4px;margin:34px 0 12px}h3{font-size:17px;margin:0 0 8px}p{margin:8px 0}.muted,small{color:var(--muted)}code{font:12px/1.6 ui-monospace,monospace;overflow-wrap:anywhere}.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));gap:10px;margin:18px 0}.stat,.case,.report,.family{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:16px}.stat b{font-size:28px;display:block;line-height:1.25;font-variant-numeric:tabular-nums}.status{font:600 12px/1.3 ui-monospace,monospace;white-space:nowrap;color:var(--muted)}.pass{color:var(--pass)}.fail{color:var(--fail)}.infra_error,.interrupted{color:var(--warn)}.case,.family,.report{margin:10px 0}.row{display:flex;align-items:baseline;justify-content:space-between;gap:14px;flex-wrap:wrap}.tags{font:12px ui-monospace,monospace;color:var(--muted)}summary{cursor:pointer;color:var(--accent);padding:5px 0}pre{white-space:pre-wrap;overflow-wrap:anywhere;padding:12px;border:1px solid var(--line);border-radius:5px;font:12px/1.5 ui-monospace,monospace}.members{padding-left:20px}input,select{font:inherit;background:var(--panel);color:var(--ink);border:1px solid var(--line);padding:9px 12px;border-radius:6px;max-width:100%}.filters{display:flex;flex-wrap:wrap;gap:10px}.filters input{flex:1;min-width:160px}footer{margin-top:35px;padding-top:18px;border-top:1px solid var(--line);color:var(--muted)}[hidden]{display:none!important}.notice{border-left:3px solid var(--warn);padding:6px 14px;margin:12px 0}.meta{display:grid;grid-template-columns:minmax(0,1fr);gap:5px}.family{padding:12px 16px}.family p{font-size:14px}@media(max-width:500px){main{padding:22px 14px}.stat b{font-size:24px}.case{padding:12px}}
'''


def shell(title,body,prefix=''):
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{esc(title)} | Kernel-Lab</title><link rel="stylesheet" href="{prefix}style.css"></head><body><main>'
            f'<header><div class="eyebrow">CurioForges / Kernel-Lab</div><h1>{esc(title)}</h1><p>{link(prefix+"index.html","Reliability dashboard")} · {link(REPO,"Repository")} · {link(KERNEL,"Atelier Kernel")}</p></header>{body}'
            '<footer>Evidence is scoped to the tested artifacts and environment. Partial samples do not certify full scenario families. No external attestation is implied.</footer></main></body></html>')


def dashboard(cases,catalog,reports,revision):
    results,newest=current_results(cases,reports)
    counts={s:sum(1 for _,row in results.values() if row['status']==s) for s in STATUSES}
    counts['NOT_RUN']=len(cases)-len(results)
    summary=''.join(f'<div class="stat"><small>{esc(label)}</small><b class="{css}">{esc(value)}</b></div>' for label,value,css in [('Passed samples',counts['PASS'],'pass'),('Failed samples',counts['FAIL'],'fail'),('Infrastructure errors',counts['INFRA_ERROR'],'infra_error'),('No current evidence',counts['NOT_RUN'],''),('Required families',len(catalog),''),('Qualified families',0,'')])
    body='<p>Public, reproducible reliability evidence for the single-host Atelier Kernel. Tests are discovered from executable modules; results are independently checked and retained by run.</p>'
    body+=f'<div class="notice"><b>NOT QUALIFIED</b> — partial Linux/Python evidence only. No stable-version certification.</div><div class="stats">{summary}</div>'
    if newest:
        m=newest['manifest']; body+=f'<h2>Latest tested artifact</h2><div class="report meta"><b>{esc(m["kernel_version"])}</b><span>Build: {link(KERNEL+"/commit/"+m["build_sha_declared"],m["build_sha_declared"])}</span><span>Kernel SHA-256: <code>{esc(m["kernel_sha256"])}</code></span><span>SDK SHA-256: <code>{esc(m["wheel_sha256"])}</code></span><span>Environment: {esc(m["platform"])} · {esc(m["python"])}</span><span>Latest run: {link("runs/"+newest["id"]+"/index.html",newest["id"])} · {badge(newest["state"])} · {esc(newest["started_at"])}</span><small>Not necessarily the newest released Kernel. The sample totals below use the most recent recorded verdict per case with identical artifact, SDK, environment and exact current test source hashes; run provenance is shown on each card. Unexecuted cases never inherit a verdict from another artifact.</small></div>'
    else: body+='<p>No published execution evidence.</p>'
    body+=f'<h2>Executable scenarios ({len(cases)})</h2><p>Current registry at <code>{esc(revision)}</code>. {link(REPO+"/blob/"+quote(revision,safe="")+"/specification/QUALIFICATION-v1.md","Qualification specification")}.</p><div class="filters"><input id="q" aria-label="Search cases" placeholder="Search tests or family ID"><select id="status" aria-label="Filter verdict"><option value="">All verdicts</option><option>PASS</option><option>FAIL</option><option>INFRA_ERROR</option><option>NOT_RUN</option></select></div><section id="cases">'
    for name,c in cases.items():
        r,s=results.get(name,(None,None)); status=s['status'] if s else 'NOT_RUN'
        current=REPO+'/blob/'+quote(revision,safe='')+'/scenarios/cases/'+name+'.py'
        body+=f'<article class="case" data-status="{status}"><div class="row"><h3>{esc(c["title"])}</h3>{badge(status)}</div><div class="tags">{esc(name)} · {esc(", ".join(c["families"]))} · {esc(", ".join(c["platforms"]))} · PARTIAL SAMPLE</div><p>{link(current,"Current test source")}</p>'
        if s:
            body+=f'<p class="muted">Run: {link("runs/"+r["id"]+"/index.html",r["id"])} · {esc(r["started_at"])} · {esc(s["elapsed_seconds"])} s · {badge(r["state"])}</p>'+evidence_details(r,s,'')
        else: body+='<p class="muted">No matching execution evidence for this source and artifact. Inspect historical runs below.</p>'
        body+='</article>'
    body+='</section><script>const q=document.getElementById("q"),st=document.getElementById("status");function filter(){for(const e of document.querySelectorAll("#cases article")){e.hidden=!!((st.value&&e.dataset.status!==st.value)||!e.textContent.toLowerCase().includes(q.value.toLowerCase()));}}q.addEventListener("input",filter);st.addEventListener("change",filter);</script>'
    body+=f'<h2>Qualification coverage ({len(catalog)} families)</h2><p>All required families remain NOT RUN as complete qualification families. Related samples are visible but are not substitutes for the required variants.</p><details><summary>Show every required family and expected invariant</summary>'
    for f in catalog:
        related=[n for n,c in cases.items() if f['id'] in c['families']]
        body+=f'<div class="family"><div class="row"><b>{esc(f["id"])}</b>{badge("NOT_RUN")}</div><p>{esc(f["scenario"])}</p><p class="muted">Expected: {esc(f["expected"])} · {esc(f["invariants"])}</p><small>Executable samples: {esc(", ".join(related) or "none")}</small></div>'
    body+='</details><h2>Execution history</h2>'
    for r in reports:
        cs={k:sum(s['status']==k for s in r['samples']) for k in STATUSES}
        body+=f'<article class="report"><div class="row"><b>{link("runs/"+r["id"]+"/index.html",r["id"])}</b>{badge(r["state"])}</div><p>{esc(r["started_at"])} · {cs["PASS"]} pass / {cs["FAIL"]} fail / {cs["INFRA_ERROR"]} infra error / {len(r["manifest"]["selected"])-len(r["samples"])} selected without result</p><small>{esc(r["note"])}</small></article>'
    body+='<p>'+link(REPO+'/blob/c4b3839a70caa45f10e5f5f589b621d04f4ddabb/reports/bootstrap-2026-12-14.md','Original six-sample bootstrap report (historical, before source snapshots)')+'</p>'
    return shell('Reliability evidence',body)


def history(r):
    m=r['manifest']; body=f'<div class="report"><b>{badge(r["state"])} · NOT QUALIFIED</b><p>{esc(r["note"])}</p><p>Started {esc(r["started_at"])} · Finished {esc(r["finished_at"] or "not recorded (interrupted)")}</p><p>{esc(m["kernel_version"])} · {esc(m["platform"])}</p><p>Build: {link(KERNEL+"/commit/"+m["build_sha_declared"],m["build_sha_declared"])}</p><p>Kernel SHA-256: <code>{esc(m["kernel_sha256"])}</code><br>SDK SHA-256: <code>{esc(m["wheel_sha256"])}</code></p><p>{link("report.json","Raw report JSON")}</p><small>{esc(r["publication_scope"])}</small></div>'
    by_case={s['case']:s for s in r['samples']}
    for n in m['selected']:
        s=by_case.get(n);body+=f'<article class="case"><div class="row"><h3>{esc(n)}</h3>{badge(s["status"] if s else "NOT_RUN")}</div>'
        body+=evidence_details(r,s,'../../') if s else '<p>No completed result journal record. Interrupted or not reached; no verdict inferred.</p>'
        body+='</article>'
    return shell(r['id'],body,'../../')


def build(root,out,revision):
    cases=discover(root); catalog=read(root/'scenarios/catalog.json'); reports=load_reports(root)
    if out.exists(): raise FileExistsError('output must not exist')
    out.mkdir(parents=True)
    (out/'style.css').write_text(STYLE,encoding='utf-8')
    (out/'index.html').write_text(dashboard(cases,catalog,reports,revision),encoding='utf-8')
    shutil.copytree(root/'reports/sources',out/'sources')
    for r in reports:
        p=out/'runs'/r['id'];shutil.copytree(root/'reports/published'/r['id'],p)
        (p/'index.html').write_text(history(r),encoding='utf-8')
    (out/'.nojekyll').touch()
    return len(cases),len(catalog),len(reports)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--revision',required=True);a=p.parse_args()
    print('cases, families, reports:',build(ROOT,a.output.resolve(),a.revision))
