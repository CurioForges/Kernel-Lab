use atelier_sdk::{AtelierDomain,DomainExecutionFailed};
use serde_json::{json,Value};
use std::sync::{Arc,Mutex};

fn contract(kind:&str)->Value{
    json!({"purpose":"Lab synchronous Rust callback","version":1,"messages":[
        {"message_type":kind,"params_schema":{"const":{}},"data_schema":{"type":"object"},
         "result_schema":{"type":"object"},"example":{"params":{},"data":{},"result":{}}}]})
}
const PREFIX:&str="lab-rust-slow-callback-";
fn token(row:&Value)->Option<String>{
    if row["source_domain"].as_str()!=Some("producer"){return None;}
    row["message"].as_str()?.strip_prefix(PREFIX).map(str::to_owned)
}
#[tokio::main]
async fn main()->Result<(),Box<dyn std::error::Error>>{
    let role=std::env::args().nth(1).expect("fixture role");
    let domain=AtelierDomain::new(role.clone());
    let entries=Arc::new(Mutex::new(Vec::<Value>::new()));
    if role=="producer"{
        let d=domain.clone();
        domain.handler("emit",contract("Emit"),move|msg|{
            let d=d.clone(); async move{
                let t=msg.data["token"].as_str().ok_or_else(||DomainExecutionFailed(json!({"reason":"token required"})))?;
                d.log("INFO",&format!("{PREFIX}{t}"),json!({})).await?;
                Ok(json!({"token":t}))
            }
        });
    }else{
        let first=entries.clone();
        let subject=role=="subject";
        domain.on_log(move|row|{
            if let Some(t)=token(&row){
                first.lock().unwrap().push(json!(["first",t,row]));
                if subject && t=="slow"{
                    std::fs::write("slow-entered", b"entered").expect("gate marker");
                    let deadline=std::time::Instant::now()+std::time::Duration::from_secs(20);
                    while !std::path::Path::new("slow-release").is_file(){
                        if std::time::Instant::now()>=deadline{
                            first.lock().unwrap().push(json!(["expired",t,row]));
                            std::fs::write("slow-expired", b"expired").expect("deadline marker");
                            return;
                        }
                        std::thread::sleep(std::time::Duration::from_millis(10));
                    }
                    first.lock().unwrap().push(json!(["finished",t,row]));
                    std::fs::write("slow-finished", b"finished").expect("finish marker");
                }
            }
        });
        let second=entries.clone();
        domain.on_log(move|row|{
            if let Some(t)=token(&row){
                second.lock().unwrap().push(json!(["second",t,row]));
            }
        });
        let d=domain.clone();
        domain.handler("state",contract("State"),move|msg|{
            let d=d.clone();let entries=entries.clone();async move{
                let command=msg.data["command"].as_str().unwrap_or("read");
                match command{
                    "cancel"=>{d.unsubscribe_logs().await?;},
                    "subscribe"=>{d.subscribe_logs().await?;},
                    "read"=>{},
                    _=>return Err(DomainExecutionFailed(json!({"reason":"unknown command"})))
                }
                let snapshot=entries.lock().unwrap().clone();
                Ok(json!({"entries":snapshot,"command":command}))
            }
        });
    }
    let d=domain.clone();
    domain.run_with(move||async move{if role!="producer"{d.subscribe_logs().await?;}Ok(())},||async{Ok(())}).await?;
    Ok(())
}
