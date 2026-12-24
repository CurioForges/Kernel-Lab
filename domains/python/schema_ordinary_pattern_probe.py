"""Ordinary bounded pattern control through public SDK."""
import asyncio,json,sys
from pathlib import Path
from atelier_sdk import AtelierDomain
role,root=sys.argv[1:3]
root=Path(root)
domain=AtelierDomain(role)
schema={"type":"string","pattern":"^[A-Z]{2}-[0-9]{3}$"}
for name, data_schema in (("pattern",schema),("control",{"type":"string"})):
    def install(name, data_schema):
        contract={"purpose":"Ordinary inventory label "+name,"version":1,"messages":[{
            "message_type":"Label","params_schema":{"const":{}},
            "data_schema":data_schema,"result_schema":{"type":"string"},
            "example":{"params":{},"data":"AB-123","result":"AB-123"}}]}
        @domain.handler(name,contract)
        async def label(msg):
            with (root/"entries.jsonl").open("a",encoding="utf-8") as f:
                f.write(json.dumps({"id":msg.message_id,"handler":name,"value":msg.data})+"\n")
            return msg.data
    install(name,data_schema)
asyncio.run(domain.run_async())
