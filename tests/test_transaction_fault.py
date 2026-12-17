import unittest
from oracles.transaction_fault import check_admission, check_terminal


class TransactionOracleTests(unittest.TestCase):
    def test_admission_valid(self):
        check_admission({'status':'execution_failed','data':'marker'},[],0,0,'marker')

    def test_admission_rejects_false_success_or_delivery(self):
        for reply, executed in [({'status':'completed'},[]),({'status':'execution_failed','data':'marker'},['executed'])]:
            with self.assertRaises(AssertionError):
                check_admission(reply,executed,0,0,'marker')

    def test_admission_rejects_partial_commit(self):
        for live, pending in [(1,0),(0,1)]:
            with self.assertRaises(AssertionError):
                check_admission({'status':'execution_failed','data':'marker'},[],live,pending,'marker')

    def test_missing_fault_is_infrastructure_error(self):
        with self.assertRaises(RuntimeError):
            check_admission({'status':'execution_failed'},[],0,0,'marker')
        with self.assertRaises(RuntimeError):
            check_terminal({'status':'execution_failed'},[1],0,'marker')

    def test_terminal_valid(self):
        check_terminal({'status':'execution_failed','data':'marker'},[1],0,'marker')

    def test_terminal_false_success_duplicate_execution_or_audit(self):
        for reply, executed, audit in [({'status':'completed'},[1],0),({'status':'execution_failed','data':'marker'},[1,2],0),({'status':'execution_failed','data':'marker'},[1],1)]:
            with self.assertRaises(AssertionError):
                check_terminal(reply,executed,audit,'marker')
