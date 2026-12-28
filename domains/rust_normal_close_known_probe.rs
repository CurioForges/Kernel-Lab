use atelier_sdk::AtelierDomain;
use serde_json::{json, Value};
use std::{future::{poll_fn, Future}, task::Poll, path::Path, time::{Duration,Instant}, sync::{Arc,Mutex}};

fn save(name:&str,v:&Value){
    let temporary=format!("{name}.tmp");
    std::fs::write(&temporary,serde_json::to_vec(v).unwrap()).unwrap();
    std::fs::rename(temporary,name).unwrap();
}
async fn gate(f:impl Fn()->bool){
    let end=Instant::now()+Duration::from_secs(12);
    while !f(){assert!(Instant::now()<end,"fixture gate deadline");tokio::time::sleep(Duration::from_millis(10)).await;}
}
#[tokio::main]
async fn main()->Result<(),Box<dyn std::error::Error>>{
    let domain=AtelierDomain::new("source");
    let receipts=Arc::new(Mutex::new(Vec::<Value>::new()));
    let journal=receipts.clone();
    domain.on_receipt(move|r|{if r["target"]=="target.finish"{journal.lock().unwrap().push(json!({"id":r["message_id"],"status":r["status"],"data":r["data"]}));}});
    let d=domain.clone();
    domain.handler("submit",json!({"purpose":"Lab known-ID waiter during normal close","version":1,"messages":[
        {"message_type":"Submit","params_schema":{"const":{}},"data_schema":{"const":{}},"result_schema":{"type":"object"},"example":{"params":{},"data":{},"result":{}}}]}),
        move |_msg|{let d=d.clone();let receipts=receipts.clone();async move{
            let id=d.send("target.finish","Finish",json!({}),json!({}),Some(Duration::from_secs(6))).await?;
            let id2=id.clone();let waiter=d.clone();
            tokio::spawn(async move{
                let mut future=Box::pin(waiter.wait_result(&id2,None));
                let mut first=true;
                let outcome=poll_fn(|cx|{
                    let state=future.as_mut().poll(cx);
                    if first {first=false;assert!(matches!(state,Poll::Pending));save("wait-pending.json",&json!({"id":id2,"stats":waiter.stats()}));}
                    state
                }).await;
                let value=match outcome{Ok(r)=>json!({"id":id2,"kind":"receipt","receipt":r}),Err(e)=>json!({"id":id2,"kind":"sdk_error","status":e.status,"data":e.data,"message_id":e.message_id})};
                save("wait-ended.json",&value);
            });
            tokio::spawn(async move{
                gate(||Path::new("go-close").is_file() && receipts.lock().unwrap().iter().any(|r|r["status"]=="started")).await;
                save("close-request.json",&json!({"stages":receipts.lock().unwrap().clone(),"stats":d.stats()}));
                d.shutdown();
            });
            Ok(json!({"id":id}))
        }});
    let close=domain.clone();
    domain.run_with(||async{Ok(())},move||async move{
        save("close-callback.json",&json!({"stats":close.stats()}));
        // Keep the application runtime alive for the disposition of its already pending waiter.
        let end=Instant::now()+Duration::from_secs(3);
        while !Path::new("wait-ended.json").is_file() && Instant::now()<end {tokio::time::sleep(Duration::from_millis(5)).await;}
        save("close-observed.json",&json!({"waiter_reported":Path::new("wait-ended.json").is_file()}));
        Ok(())
    }).await?;
    save("run-return.json",&json!({"stats":domain.stats()}));
    Ok(())
}
