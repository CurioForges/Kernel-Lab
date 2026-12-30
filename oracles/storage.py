"""Independent expected set, sort and write-isolation checks."""
import json


def exact(a,b):
    return json.dumps(a,sort_keys=True,separators=(',',':'),ensure_ascii=False)==json.dumps(b,sort_keys=True,separators=(',',':'),ensure_ascii=False)


def matching(records,params,limit):
    return [key for key,record,stored_params in records if all((k in record and exact(record[k],v)) or (k in stored_params and exact(stored_params[k],v)) for k,v in params.items())][:limit]


def check_ids(reply,wanted):
    assert reply['count']==len(reply['items']),reply
    actual=[r['record_id'] for r in reply['items']]
    assert actual==wanted,(actual,wanted)


def check_denied_writes(receipts,before,after):
    assert len(receipts)==3 and all(r['status']=='execution_failed' and r.get('data',{}).get('error')=='storage_execution_failed' and 'cross-domain write forbidden' in r['data'].get('reason','') for r in receipts),receipts
    assert before==after,'foreign domain data changed'


def check_page(reply,wanted,has_more):
    check_ids(reply,wanted)
    assert reply['has_more'] is has_more,reply
    cursor=reply['next_cursor']
    assert (isinstance(cursor,str) and bool(cursor)) if has_more else cursor is None,reply
    return cursor
