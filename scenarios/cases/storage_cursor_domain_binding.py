"""An ordinary storage continuation is bound to the explicitly selected domain."""
from oracles.ledger import query
from oracles.storage import check_page
from scenarios.storage_fixture import attach_storage,call,op,success
CASE={"id":"storage_cursor_domain_binding","title":"Unchanged cursor cannot continue a different authorized domain query",
      "families":["F09"],"scope":"partial family sample","platforms":["linux","windows"],
      "sources":["controller/lab.py","domains/python/storage_probe.py","oracles/ledger.py","oracles/storage.py","scenarios/storage_fixture.py"]}
def run(lab):
    roles=("cursoralpha","cursorbeta")
    for role in roles:
        attach_storage(lab,role)
        for ident,rank in (("a",1),("b",2)):
            receipt,=call(lab,role,op("StorageInsert",{"record_id":ident,"category":"proof"},{"rank":rank,"source":role}))
            assert success(receipt)["inserted"]
    def physical():
        return {r:query(lab.db,f"SELECT record_id,data FROM store_{r} ORDER BY record_id") for r in roles}
    before=physical()
    base={"page":True,"category":"proof","limit":1,"cursor":None,"order_by":{"column":"data","key":"rank","type":"integer","direction":"asc"}}
    def page(role,cursor=None):
        rec,=call(lab,roles[0],op("StorageQuery",dict(base,domain=role,cursor=cursor)))
        return rec
    first=page(roles[0]);cursor=check_page(success(first),["a"],True)
    assert first["data"]["items"][0]["data"]["source"]==roles[0]
    fresh=page(roles[1]);other_cursor=check_page(success(fresh),["a"],True)
    assert fresh["data"]["items"][0]["data"]["source"]==roles[1]
    refused=page(roles[1],cursor)
    assert refused["status"]=="contract_invalid" and refused["data"]["error"]=="invalid_storage_query",refused
    assert "items" not in refused["data"] and "next_cursor" not in refused["data"]
    original=page(roles[0],cursor);check_page(success(original),["b"],False)
    other=page(roles[1],other_cursor);check_page(success(other),["b"],False)
    assert original["data"]["items"][0]["data"]["source"]==roles[0]
    assert other["data"]["items"][0]["data"]["source"]==roles[1]
    assert physical()==before
    lab.save(lab.root/"cursor-domain-proof.json",{"first":first,"fresh":fresh,"refused":refused,"original":original,"other":other,"rows":before})
    return {"domains":list(roles),"preserved_rows":4,"query_receipts":5}
