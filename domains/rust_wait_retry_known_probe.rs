use atelier_sdk::{AtelierDomain,DomainExecutionFailed};
use serde_json::{json,Value};
use std::{sync::{Arc,Mutex},time::{Duration,Instant},path::Path};

fn save(name:&str,v:&Value){
    let temporary=format!("{name}.tmp");
    std::fs::write(&temporary,serde_json::to_vec(v).unwrap()).unwrap();
    std::fs::rename(temporary,name).unwrap();
}
async fn gate(mut f:impl FnMut()->bool){
    let deadline=Instant::now()+Duration::from_secs(16);
    while !f(){
        assert!(Instant::now()<deadline,"fixture gate deadline");
        tokio::time::sleep(Duration::from_millis(10)).await;
    }
}
#[tokio::main]
async fn main()->Result<(),Box<dyn std::error::Error>>{
    let domain=AtelierDomain::new("source");
    let receipts=Arc::new(Mutex::new(Vec::<Value>::new()));
    let journal=receipts.clone();
    domain.on_receipt(move|row|{
        if row["target"]=="target.finish"{
            journal.lock().unwrap().push(json!({"id":row["message_id"],"status":row["status"],"data":row["data"]}));
        }
    });
    let d=domain.clone();
    let contract=json!({"purpose":"Known Rust request ID after local wait timeout","version":1,"messages":[
        {"message_type":"Once","params_schema":{"const":{}},"data_schema":{"const":{}},
         "result_schema":{"type":"object"},"example":{"params":{},"data":{},"result":{}}}]});
    domain.handler("once",contract,move|_msg|{
        let d=d.clone();let receipts=receipts.clone();
        async move{
            let baseline=d.stats().results;
            let id=d.send("target.finish","Finish",json!({}),json!({}),Some(Duration::from_secs(6))).await?;
            gate(||receipts.lock().unwrap().iter().any(|r|r["status"]=="started")).await;
            let error=match d.wait_result(&id,Some(Duration::from_millis(250))).await{
                Err(e)=>e,
                Ok(r)=>return Err(DomainExecutionFailed(json!({"unexpected":r}))),
            };
            assert_eq!(error.status,"local_timeout");
            let snapshot=receipts.lock().unwrap().clone();
            save("timed-out.json",&json!({"id":id,"outcome":error.status,"error_data":error.data,
                "error_message_id":error.message_id,"stats":{"results":d.stats().results},
                "baseline":{"results":baseline},"receipts":snapshot}));
            gate(||receipts.lock().unwrap().iter().any(|r|r["status"]=="completed")).await;
            let snapshot=receipts.lock().unwrap().clone();
            save("terminal-not-consumed.json",&json!({"id":id,"stats":{"results":d.stats().results},"receipts":snapshot}));
            gate(||Path::new("retry-known-id").is_file()).await;
            let result=d.wait_result(&id,Some(Duration::from_secs(5))).await?;
            let snapshot=receipts.lock().unwrap().clone();
            let value=json!({"id":id,"result":result,"stats":{"results":d.stats().results},"receipts":snapshot});
            save("retried.json",&value);
            Ok(value)
        }
    });
    domain.run_with(||async{Ok(())},||async{Ok(())}).await?;
    Ok(())
}
