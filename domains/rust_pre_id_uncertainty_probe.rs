use atelier_sdk::AtelierDomain;
use serde_json::{json,Value};
use std::{sync::{Arc,Mutex},time::{Duration,Instant},path::Path};

fn save(name:&str,v:&Value){
    let tmp=format!("{name}.tmp");
    std::fs::write(&tmp,serde_json::to_vec(v).unwrap()).unwrap();
    std::fs::rename(tmp,name).unwrap();
}
fn slots(d:&AtelierDomain)->Value{
    let s=d.stats();
    json!({"pending":s.pending,"results":s.results,"orphans":s.orphans,
           "transport_closed":s.transport_closed})
}
async fn gate(mut f:impl FnMut()->bool){
    let deadline=Instant::now()+Duration::from_secs(10);
    while !f(){
        assert!(Instant::now()<deadline,"owned fixture gate expired");
        tokio::time::sleep(Duration::from_millis(10)).await;
    }
}
#[tokio::main]
async fn main()->Result<(),Box<dyn std::error::Error>>{
    let d=AtelierDomain::new("source");
    let events=Arc::new(Mutex::new(Vec::<Value>::new()));
    let copies=events.clone();
    d.on_receipt(move|row|{
        if row["target"]=="worker0.echo"{
            copies.lock().unwrap().push(row);
        }
    });
    d.handler("ready",json!({"purpose":"Ordinary source readiness","version":1,"messages":[
        {"message_type":"Ready","params_schema":{"const":{}},"data_schema":{"const":{}},
         "result_schema":{"type":"object"},"example":{"params":{},"data":{},"result":{}}}
    ]}),|_|async{Ok(json!({"ready":true}))});
    let source=d.clone();
    d.run_with(move||async move{
        tokio::spawn(async move{
            gate(||Path::new("go-timeout").is_file()).await;
            let baseline=slots(&source);
            let error=source.send("worker0.echo","Echo",json!({}),json!({"id":"rust-uncertain","mode":"echo"}),Some(Duration::from_millis(450))).await.expect_err("no ID before release");
            let cut=events.lock().unwrap().clone();
            assert!(cut.is_empty());
            assert_eq!(error.status,"local_timeout");
            assert_eq!(error.data,json!({"submitted":true}));
            assert!(error.message_id.is_none());
            save("local-timeout.json",&json!({"status":error.status,"data":error.data,"message_id":error.message_id,
                "baseline":baseline,"slots":slots(&source),"receipts":cut}));
            gate(||events.lock().unwrap().len()>=4).await;
            let rows=events.lock().unwrap().clone();
            assert_eq!(rows.len(),4);
            let id=rows[0]["message_id"].as_str().unwrap().to_owned();
            let result=source.wait_result(&id,Some(Duration::from_secs(3))).await.unwrap();
            save("finished.json",&json!({"id":id,"result":result,"receipts":rows,"slots":slots(&source)}));
        });
        Ok(())
    },||async{Ok(())}).await?;
    Ok(())
}
