import copy
import hashlib
import subprocess
import unittest
from pathlib import Path
from unittest.mock import Mock
from scenarios.cases.durable_backpressure import probe_while_paused
from oracles.backpressure import check_pressure
from oracles.process_group import check_group

class PressureOracle(unittest.TestCase):
    def setUp(self):
        self.paused={'bytes':3*1024*1024,'read_count':0,'probe_completed':True}
        h=hashlib.sha256(b'00000000|x').hexdigest()
        self.delivery=[{'index':0,'sha256':h,'message_id':'mid','source':'flood','delivery':'durable'}]
        self.receipts=[{'frame_type':'receipt','seq':2,'status':s,'message_id':'mid','target':'slow.sink','policy':'durable','data':{'index':0,'sha256':h} if s=='completed' else None} for s in ('sent','received','started','completed')]
        self.audit=[('mid','completed')];self.snap={'integrity':[('ok',)],'duplicate_terminal':[],'live':0,'outbox':0}
    def check(self):return check_pressure(1,10,self.paused,self.delivery,self.receipts,self.audit,self.snap)
    def test_good(self):self.assertEqual(self.check()['messages'],1)
    def test_cutpoint(self):
        self.paused['bytes']=1
        with self.assertRaises(RuntimeError):self.check()
    def test_probe(self):
        self.paused['probe_completed']=False
        with self.assertRaises(AssertionError):self.check()
    def test_live_probe_timeout_is_verdict_and_is_journaled(self):
        lab=Mock(root=Path('/not-written'))
        lab.call_args=Mock(return_value=['call'])
        lab.cli.side_effect=subprocess.TimeoutExpired('call',5)
        with self.assertRaisesRegex(AssertionError,'unrelated domain'):
            probe_while_paused(lab,48,3*1024*1024,0)
        self.assertTrue(lab.save.call_args.args[1]['probe_timed_out'])
    def test_duplicate(self):
        self.delivery+=copy.deepcopy(self.delivery)
        with self.assertRaises(AssertionError):self.check()
    def test_corrupt_payload(self):
        self.delivery[0]['sha256']='bad'
        with self.assertRaises(AssertionError):self.check()
    def test_receipt(self):
        self.receipts.pop(1)
        with self.assertRaises(AssertionError):self.check()
    def test_audit(self):
        self.audit=[]
        with self.assertRaises(AssertionError):self.check()
    def test_outbox(self):
        self.snap['outbox']=1
        with self.assertRaises(AssertionError):self.check()

class GroupOracle(unittest.TestCase):
    def test_good(self):self.assertEqual(check_group(12,13,12,{12:True,13:True},{12:True,13:True})['group'],12)
    def test_invalid_cutpoint(self):
        with self.assertRaises(RuntimeError):check_group(12,13,12,{12:True,13:False},{12:True,13:True})
    def test_surviving_descendant(self):
        with self.assertRaises(AssertionError):check_group(12,13,12,{12:True,13:True},{12:True,13:False})

    def test_pid_by_pid_stop_cannot_prove_group_stop(self):
        with self.assertRaises(RuntimeError):
            check_group(12,13,12,{12:True,13:True,14:False},{12:True,13:True,14:True},witness=14)
    def test_whole_group_requires_witness_exit(self):
        stopped={12:True,13:True,14:True}
        with self.assertRaises(AssertionError):
            check_group(12,13,12,stopped,{12:True,13:True,14:False},witness=14)
        self.assertEqual(check_group(12,13,12,stopped,stopped,witness=14)['witness'],14)
