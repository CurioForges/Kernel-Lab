"""Check the evidence publisher rather than assuming that its claims are valid."""
import copy
import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from scenarios.registry import discover

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('lab_site_builder', ROOT/'site/build.py')
site = importlib.util.module_from_spec(spec)
spec.loader.exec_module(site)


class EvidenceSiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = discover(ROOT)
        cls.reports = site.load_reports(ROOT)

    def test_discovery_without_manual_list(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            shutil.copytree(ROOT/'scenarios', root/'scenarios', ignore=shutil.ignore_patterns('__pycache__'))
            for name in ('controller','domains','oracles'):
                shutil.copytree(ROOT/name,root/name,ignore=shutil.ignore_patterns('__pycache__'))
            (root/'scenarios/cases/automatic_probe.py').write_text(
                "CASE={'id':'automatic_probe','title':'Auto discovery','families':['A01'],'scope':'partial family sample','platforms':['linux'],'sources':[]}\ndef run(lab): return {}\n",encoding='utf-8')
            found = discover(root)
            self.assertIn('automatic_probe',found)
            selected,_=site.current_results(found,self.reports)
            self.assertNotIn('automatic_probe',selected)
            page=site.dashboard(found,site.read(root/'scenarios/catalog.json'),self.reports,'test')
            self.assertIn('Auto discovery',page)
            self.assertIn('NOT RUN',page)

    def fixture_report(self):
        # Synthetic selector inputs, independent of the latest real build.
        name, case = next(iter(self.cases.items()))
        manifest = {'build_sha_declared':'1'*40,'kernel_sha256':'2'*64,
                    'wheel_sha256':'3'*64,'platform':'test-platform','python':'test-runtime'}
        row = {'case':name,'source_hashes':dict(case['source_hashes']),'status':'PASS'}
        return name, {'manifest':manifest,'samples':[row]}

    def test_no_carry_across_new_binary(self):
        _, old = self.fixture_report()
        newer=copy.deepcopy(old)
        newer['manifest']['kernel_sha256']='0'*64
        newer['samples']=[]
        selected,_=site.current_results(self.cases,[newer,old])
        self.assertEqual(selected,{})

    def test_no_carry_across_changed_source(self):
        name, old = self.fixture_report()
        selected,_=site.current_results(self.cases,[old])
        self.assertIn(name,selected)
        changed=copy.deepcopy(self.cases)
        path=next(iter(changed[name]['source_hashes']))
        changed[name]['source_hashes'][path]='0'*64
        selected,_=site.current_results(changed,[old])
        self.assertNotIn(name,selected)

    def test_latest_failure_wins(self):
        name, old = self.fixture_report()
        newer=copy.deepcopy(old)
        newer['samples'][0]['status']='FAIL'
        selected,_=site.current_results(self.cases,[newer,old])
        self.assertEqual(selected[name][1]['status'],'FAIL')

    def test_report_tamper_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            shutil.copytree(ROOT/'reports',root/'reports',ignore=shutil.ignore_patterns('__pycache__'))
            p=next((root/'reports/published').glob('*/report.json'))
            r=site.read(p)
            r['samples'][0]['status']='FAIL' if r['samples'][0]['status']=='PASS' else 'PASS'
            p.write_text(json.dumps(r),encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'verdict differs'):
                site.load_reports(root)

    def test_archive_tamper_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            shutil.copytree(ROOT/'reports',root/'reports',ignore=shutil.ignore_patterns('__pycache__'))
            p=next((root/'reports/published').glob('*/*.zip'))
            p.write_bytes(p.read_bytes()+b'changed')
            with self.assertRaisesRegex(ValueError,'archive digest'):
                site.load_reports(root)

    def test_no_source_tampering(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            shutil.copytree(ROOT/'reports',root/'reports',ignore=shutil.ignore_patterns('__pycache__'))
            r=site.read(next((root/'reports/published').glob('*/report.json')))
            h=next(iter(r['samples'][0]['source_hashes'].values()))
            p=root/'reports/sources'/f'{h}.txt'; p.write_bytes(p.read_bytes()+b'changed')
            with self.assertRaisesRegex(ValueError,'changed tested source'):
                site.load_reports(root)

    def test_local_site_and_history(self):
        with tempfile.TemporaryDirectory() as temp:
            out=Path(temp)/'site'
            self.assertEqual(site.build(ROOT,out,'test'),(len(self.cases),len(site.read(ROOT/'scenarios/catalog.json')),len(self.reports)))
            for r in self.reports:
                self.assertTrue((out/'runs'/r['id']/'index.html').exists())
                for row in r['samples']:
                    self.assertTrue((out/'runs'/r['id']/row['archive']['file']).exists())
            self.assertIn('NOT QUALIFIED',(out/'index.html').read_text(encoding='utf-8'))


if __name__=='__main__': unittest.main()
