import unittest
from oracles.storage import matching,check_ids,check_page,check_denied_writes

class StorageOracleTests(unittest.TestCase):
    def test_exact_types(self):
        rows=[('null',{'x':None},{}),('missing',{},{}),('true',{'x':True},{}),('one',{'x':1},{})]
        self.assertEqual(matching(rows,{'x':None},10),['null'])
        self.assertEqual(matching(rows,{'x':1},10),['one'])
    def test_either_column_and_limit(self):
        self.assertEqual(matching([('a',{}, {'x':1}),('b',{'x':1},{}),('c',{}, {})],{'x':1},1),['a'])
    def test_wrong_order(self):
        with self.assertRaises(AssertionError):check_ids({'count':2,'items':[{'record_id':'b'},{'record_id':'a'}]},['a','b'])
    def test_false_final_page(self):
        with self.assertRaises(AssertionError):check_page({'count':1,'items':[{'record_id':'a'}],'has_more':False,'next_cursor':None},['a'],True)
    def test_foreign_mutation(self):
        denied={'status':'execution_failed','data':{'error':'storage_execution_failed','reason':'cross-domain write forbidden'}}
        check_denied_writes([denied]*3,{'a':1},{'a':1})
        with self.assertRaises(AssertionError):check_denied_writes([denied]*3,{'a':1},{'a':2})
    def test_wrong_rejection(self):
        with self.assertRaises(AssertionError):check_denied_writes([{'status':'contract_invalid'}]*3,{}, {})
    def test_false_success(self):
        with self.assertRaises(AssertionError):check_denied_writes([{'status':'completed'}]*3,{}, {})
