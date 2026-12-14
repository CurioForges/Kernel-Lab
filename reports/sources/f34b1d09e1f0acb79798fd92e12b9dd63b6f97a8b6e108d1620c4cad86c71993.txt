"""Single discovery path for execution and public inventory. No hand-maintained case list."""
import hashlib
import importlib.util
import json
import re
from pathlib import Path


def discover(root):
    root = Path(root).resolve()
    families = {c['id'] for c in json.loads((root / 'scenarios/catalog.json').read_text(encoding='utf-8'))}
    found = {}
    for path in sorted((root / 'scenarios/cases').glob('*.py')):
        if path.name.startswith('_'):
            continue
        spec = importlib.util.spec_from_file_location('kernel_lab_case_' + path.stem, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        case = dict(module.CASE)
        ident = case['id']
        if (not re.fullmatch(r'[a-z][a-z0-9_-]*', ident) or ident != path.stem or ident in found
                or not case['families'] or not set(case['families']) <= families
                or len(set(case['families'])) != len(case['families'])
                or not case['title'] or not case['platforms'] or case['scope'] != 'partial family sample'
                or not callable(module.run)):
            raise ValueError(f'invalid/duplicate case: {path}')
        files = [path.relative_to(root).as_posix(), *case['sources'], 'scenarios/registry.py']
        hashes = {}
        for source in files:
            target = (root / source).resolve()
            if not target.is_relative_to(root) or not target.is_file() or Path(source).is_absolute():
                raise ValueError(f'invalid source: {source}')
            hashes[source] = hashlib.sha256(target.read_bytes()).hexdigest()
        case.update(run=module.run, source_hashes=hashes)
        found[ident] = case
    if not found:
        raise ValueError('no executable cases discovered')
    return found
