//! Laboratory peer built against the frozen public Rust SDK.
use atelier_sdk::{AtelierDomain, DomainExecutionFailed};
use serde_json::{Value, json};
use std::{fs::OpenOptions, io::Write, path::PathBuf, time::Duration};

fn contract(kind: &str) -> Value {
    json!({"purpose":"Route one laboratory message","version":1,"messages":[{
        "message_type": kind,"params_schema":{"const":{}},"data_schema":{"type":"object"},
        "result_schema":{"type":"object"},"example":{"params":{},"data":{},"result":{}}
    }]})
}

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut args = std::env::args().skip(1);
    let role = args.next().ok_or("missing domain role")?;
    let root = PathBuf::from(args.next().ok_or("missing witness directory")?);
    let domain = AtelierDomain::new(&role);
    domain.handler("work", contract("Work"), move |msg| {
        let root = root.clone();
        let role = role.clone();
        async move {
            let row = json!({"receiver": role, "id": msg.message_id, "input": msg.data});
            for suffix in ["entries", "effects"] {
                let mut file = OpenOptions::new().create(true).append(true)
                    .open(root.join(format!("{role}-{suffix}.jsonl")))
                    .map_err(|e| DomainExecutionFailed(json!({"io": e.to_string()})))?;
                writeln!(file, "{row}")
                    .map_err(|e| DomainExecutionFailed(json!({"io": e.to_string()})))?;
            }
            Ok(json!({"echo": msg.data}))
        }
    });
    let client = domain.clone();
    domain.handler("drive", contract("Drive"), move |msg| {
        let client = client.clone();
        async move {
            let target = msg.data["target"].as_str()
                .ok_or_else(|| DomainExecutionFailed(json!({"reason":"missing target"})))?;
            let timeout = Some(Duration::from_secs(6));
            let mid = client.send(target, "Work", json!({}), msg.data["input"].clone(), timeout).await?;
            let reply = client.wait_result(&mid, timeout).await?;
            Ok(json!({"sent_id":mid,"result":{"message_id":reply.message_id,
                "target":reply.target,"status":reply.status,"data":reply.data}}))
        }
    });
    domain.run().await?;
    Ok(())
}
