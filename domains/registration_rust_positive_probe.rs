use atelier_sdk::{AtelierDomain, DomainExecutionFailed};
use serde_json::{json, Value};
use std::fs::OpenOptions;
use std::io::Write;
use std::path::PathBuf;

fn fail(error: impl std::fmt::Display) -> DomainExecutionFailed {
    DomainExecutionFailed(json!({"reason":error.to_string()}))
}

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = std::env::args().collect();
    let role = args[1].clone();
    let root = PathBuf::from(&args[2]);
    let schema: Vec<(&str, Vec<&str>)> = match role.as_str() {
        "rustsingle" => vec![("primary",vec!["First"])],
        "rustmulti" => vec![("primary",vec!["First","Second"]),("aux",vec!["Aux"])],
        _ => return Err("invalid fixture role".into()),
    };
    let domain = AtelierDomain::new(role.clone());
    for (handler, kinds) in schema {
        let messages: Vec<Value> = kinds.iter().map(|kind| {
            let data = json!({"token":kind});
            let result = json!({"role":role,"handler":handler,"kind":kind});
            json!({"message_type":kind,"params_schema":{"const":{}},"data_schema":{"const":data},
                   "result_schema":{"const":result},"example":{"params":{},"data":data,"result":result}})
        }).collect();
        let role = role.clone();
        let file = root.join("rust-entries.jsonl");
        domain.handler(handler,json!({"purpose":format!("{} {}",role,handler),"version":1,"messages":messages}), move |msg| {
            let role = role.clone();
            let file = file.clone();
            async move {
                let kind = &msg.data["token"];
                let result = json!({"role":role,"handler":handler,"kind":kind});
                let row = json!({"id":msg.message_id,"target":format!("{}.{}",role,handler),"data":msg.data,"result":result});
                let mut f = OpenOptions::new().create(true).append(true).open(file).map_err(fail)?;
                writeln!(f,"{}",row).map_err(fail)?;
                Ok(result)
            }
        });
    }
    domain.run().await?;
    Ok(())
}
