"""Negative controls for raw-wire and target-exit oracles; not Kernel outcomes."""
import copy
import json
import unittest
from oracles.identity import check_identity
from oracles.target_exit import check_target_exit
from scenarios.backlog import render


def wire_fixture():
    def receipt(seq,target,mid,lid,status='completed'):
        return {'seq':seq,'target':target,'message_id':mid,'logical_id':lid,'status':status}
    a,b='worker0.echo','worker1.echo'
    fan=[receipt(2,a,'a','fan'),receipt(2,b,'b','fan'),receipt(2,'absent.echo','c','fan','target_invalid')]
    groups=[('fanout',2,fan),('duplicate',2,copy.deepcopy(fan)),('volatile',3,[receipt(3,a,'d','vol')]),('volatile_repeat',3,[receipt(3,a,'d','vol')]),('ephemeral',4,[receipt(4,a,'e','e1')]),('ephemeral_repeat',4,[receipt(4,a,'f','e2')]),('zero',0,[receipt(0,a,'g','z1')]),('zero_repeat',0,[receipt(0,a,'h','z2')])]
    traces=[{'label':label,'request':{'seq':seq},'receipts':rs} for label,seq,rs in groups]
    executed=[{'id':i,'role':r,'message_id':m} for i,r,m in [('fan','worker0','a'),('fan','worker1','b'),('vol','worker0','d'),('eph','worker0','e'),('eph','worker0','f'),('zero','worker0','g'),('zero','worker0','h')]]
    return traces,executed,[('a','completed'),('b','completed'),('c','target_invalid'),('g','completed'),('h','completed')]


class IdentityOracleTests(unittest.TestCase):
    def test_valid(self): self.assertEqual(check_identity(*wire_fixture())['actual_executions'],7)
    def test_split_logical_identity(self):
        t,e,a=wire_fixture();t[0]['receipts'][1]['logical_id']='wrong'
        with self.assertRaises(AssertionError): check_identity(t,e,a)
    def test_replay_identity_changed(self):
        t,e,a=wire_fixture();t[1]['receipts'][0]['message_id']='new'
        with self.assertRaises(AssertionError): check_identity(t,e,a)
    def test_duplicate_side_effect(self):
        t,e,a=wire_fixture();e.append(e[0])
        with self.assertRaises(AssertionError): check_identity(t,e,a)
    def test_ephemeral_reuse(self):
        t,e,a=wire_fixture();t[5]['receipts'][0]['message_id']='e'
        with self.assertRaises(AssertionError): check_identity(t,e,a)
    def test_nonpersistent_audit(self):
        t,e,a=wire_fixture();a.append(('d','completed'))
        with self.assertRaises(AssertionError): check_identity(t,e,a)


class TargetExitOracleTests(unittest.TestCase):
    def good(self):
        data={'execution_outcome':'unknown'}
        return ['m',{'message_id':'m','status':'execution_failed','data':data},[('execution_failed',json.dumps(data))],[{'message_id':'m'}],[],0]
    def test_valid(self): check_target_exit(*self.good())
    def test_false_success(self):
        args=self.good();args[1]['status']='completed'
        with self.assertRaises(AssertionError): check_target_exit(*args)
    def test_wrong_certainty(self):
        args=self.good();args[1]['data']['execution_outcome']='not_executed'
        with self.assertRaises(AssertionError): check_target_exit(*args)
    def test_duplicate_execution(self):
        args=self.good();args[3].append({'message_id':'m'})
        with self.assertRaises(AssertionError): check_target_exit(*args)
    def test_stale_queue(self):
        args=self.good();args[5]=1
        with self.assertRaises(AssertionError): check_target_exit(*args)


class InventoryTests(unittest.TestCase):
    def test_auto_mapping_and_gap(self):
        cat=[{'id':'A01','scenario':'first'},{'id':'A02','scenario':'second'}]
        before=render(cat,{'one':{'families':['A01']}})
        after=render(cat,{'one':{'families':['A01']},'two':{'families':['A02']}})
        self.assertIn('| A02 | UNIMPLEMENTED |',before)
        self.assertIn('| A02 | PARTIAL | [two]',after)
        self.assertIn('Families without any executable sample: 0',after)
        self.assertIn('Families with complete qualification: 0',after)
