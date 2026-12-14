import json
import unittest
from oracles.recovery import unchanged,recovered

class RecoveryOracleTests(unittest.TestCase):
    def setUp(self):
        self.before={'live':[('started','{}')],'audit':[],'outbox':[(1,'{}',1)]}
        self.after={'live':[],'outbox':[],'audit':[('execution_failed',json.dumps({'error':'kernel_restarted_with_inflight_delivery','execution_outcome':'unknown'}))]}
        self.executions=[{'message_id':'m'}]
    def test_valid(self):
        unchanged(self.before,self.before);recovered(self.after,self.executions,'m')
    def test_half_commit(self):
        with self.assertRaises(AssertionError): unchanged(self.before,dict(self.before,live=[]))
    def test_stale(self):
        with self.assertRaises(AssertionError): recovered(dict(self.after,outbox=[1]),self.executions,'m')
    def test_duplicate_terminal(self):
        with self.assertRaises(AssertionError): recovered(dict(self.after,audit=self.after['audit']*2),self.executions,'m')
    def test_false_success(self):
        with self.assertRaises(AssertionError): recovered(dict(self.after,audit=[('completed','{}')]),self.executions,'m')
    def test_replay(self):
        with self.assertRaises(AssertionError): recovered(self.after,self.executions*2,'m')
    def test_half_commit_from_failed_outbox_delete(self):
        for state in (dict(self.before, live=[]), dict(self.before, audit=self.after['audit']),
                      dict(self.before, outbox=[])):
            with self.subTest(state=state), self.assertRaises(AssertionError):
                unchanged(self.before,state)
