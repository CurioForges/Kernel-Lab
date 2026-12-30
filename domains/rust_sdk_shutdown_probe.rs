use atelier_sdk::{AtelierDomain,DomainExecutionFailed};
use serde_json::{json,Value};
use std::{fs,io::Write,path::{Path,PathBuf},time::Duration};
fn fail(e:impl std::fmt::Display)->DomainExecutionFailed{DomainExecutionFailed(json!({"reason":e.to_string()}))}
fn publish(path:&Path,data:&Value){let tmp=path.with_extension("tmp");fs::write(&tmp,data.to_string()).unwrap();fs::rename(tmp,path).unwrap();}
#[tokio::main]
async fn main()->Result<(),Box<dyn std::error::Error>>{
    let a:Vec<String>=std::env::args().collect();let role=a[1].clone();let root=PathBuf::from(&a[2]);
    let domain=AtelierDomain::new(role.clone());let entries=root.join("shutdown-target.jsonl");
    domain.handler("echo",json!({"purpose":"Lab ordinary Rust shutdown control","version":1,"messages":[{"message_type":"EchoShutdown","params_schema":{"const":{}},"data_schema":{"type":"object"},"result_schema":{"type":"object"},"example":{"params":{},"data":{},"result":{}}}]}),move |msg|{
        let entries=entries.clone();async move{let mut f=fs::OpenOptions::new().create(true).append(true).open(entries).map_err(fail)?;
        writeln!(f,"{}",json!({"id":msg.message_id,"token":msg.data["token"]})).map_err(fail)?;Ok(msg.data)}
    });
    let start_domain=domain.clone();let close_domain=domain.clone();let start_root=root.clone();let close_root=root.clone();let subject=role=="subject";
    domain.run_with(move ||async move{
        if subject{
            let initial=start_domain.request("target.echo","EchoShutdown",json!({}),json!({"token":"before"}),Some(Duration::from_secs(5))).await?;
            publish(&start_root.join("before.json"),&serde_json::to_value(initial).unwrap());
            tokio::spawn(async move{for _ in 0..1000{if start_root.join("normal-shutdown").is_file(){start_domain.shutdown();return;}tokio::time::sleep(Duration::from_millis(20)).await;}start_domain.shutdown();});
        }Ok(())
    },move ||async move{
        if subject{
            assert!(close_root.join("normal-shutdown").is_file());let before=close_domain.stats();
            let s=close_domain.send("target.echo","EchoShutdown",json!({}),json!({"token":"closed-send"}),Some(Duration::from_secs(1))).await.unwrap_err();
            let r=close_domain.request("target.echo","EchoShutdown",json!({}),json!({"token":"closed-request"}),Some(Duration::from_secs(1))).await.unwrap_err();
            let attempts=[json!({"method":"send","status":s.status,"data":s.data,"message_id":s.message_id}),json!({"method":"request","status":r.status,"data":r.data,"message_id":r.message_id})];
            publish(&close_root.join("after.json"),&json!({"attempts":attempts,"before":before,"after":close_domain.stats()}));
        }Ok(())
    }).await?;Ok(())
}
