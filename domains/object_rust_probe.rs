use atelier_sdk::{AtelierDomain, DomainExecutionFailed};
use serde_json::{json, Value};
use std::{path::PathBuf, sync::Arc};
use tokio::{fs::File, io::{AsyncReadExt, AsyncWriteExt}, sync::Mutex};

fn err(value: impl std::fmt::Display) -> DomainExecutionFailed {
    DomainExecutionFailed(json!({"reason": value.to_string()}))
}

async fn visible(client: &AtelierDomain, key: &str) -> Result<Value, DomainExecutionFailed> {
    let listing = client.list_objects(None).await?;
    let list: Vec<_> = listing["objects"].as_array().ok_or_else(|| err("invalid list"))?
        .iter().map(|m| json!([m["owner"], m["virtual_path"], m["size"]])).collect();
    match client.get_object(key, None).await {
        Ok(m) => {
            let mut f = client.open_vfs(key, None).await?;
            let mut bytes = Vec::new();
            f.read_to_end(&mut bytes).await.map_err(err)?;
            Ok(json!({"listing":list,"meta":[m["owner"], m["virtual_path"], m["size"]],"bytes":bytes}))
        }
        Err(e) if e.status == "execution_failed" && e.data["error"] == "object_not_found" =>
            Ok(json!({"listing":list,"status":e.status,"error":e.data["error"]})),
        Err(e) => Err(e.into()),
    }
}

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let role = std::env::args().nth(1).ok_or("missing role")?;
    let domain = AtelierDomain::new(&role);
    let client = domain.clone();
    let pending: Arc<Mutex<Option<(String, PathBuf, File)>>> = Arc::new(Mutex::new(None));
    let contract = json!({"purpose":"Prove normal Rust staging and explicit publication","version":1,"messages":[{
        "message_type":"ObjectStep","params_schema":{"const":{}},"data_schema":{"type":"object"},
        "result_schema":{"type":"object"},"example":{"params":{},"data":{},"result":{}}
    }]});
    domain.handler("step", contract, move |msg| {
        let client = client.clone();
        let pending = pending.clone();
        async move {
            let op = msg.data["op"].as_str().ok_or_else(|| err("missing operation"))?;
            let key = msg.data["key"].as_str().ok_or_else(|| err("missing key"))?;
            if !matches!(key, "published.bin" | "abandoned.bin") {
                return Err(err("not a fixture path"));
            }
            let mut slot = pending.lock().await;
            match op {
                "stage" => {
                    if slot.is_some() { return Err(err("already staged")); }
                    let version = msg.data["version"].as_u64().filter(|v| *v < 3)
                        .ok_or_else(|| err("not a fixture version"))?;
                    let bytes: Vec<u8> = (0..1024).map(|i| ((i * 7 + 3 + version * 37) % 256) as u8).collect();
                    let (path, mut file) = client.new_staging_file().await?;
                    file.write_all(&bytes).await.map_err(err)?;
                    file.flush().await.map_err(err)?;
                    file.sync_all().await.map_err(err)?;
                    let written = file.metadata().await.map_err(err)?.len();
                    *slot = Some((key.to_owned(), path, file));
                    Ok(json!({"bytes_written":written,"public":visible(&client,key).await?}))
                }
                "put" | "drop" => {
                    let (owned, path, file) = slot.take().ok_or_else(|| err("no staged file"))?;
                    if owned != key { return Err(err("not the staged object")); }
                    drop(file);
                    if op == "put" {
                        let m = client.put_object(key, &path).await?;
                        Ok(json!({"put_meta":[m["owner"],m["virtual_path"],m["size"]],
                            "public":visible(&client,key).await?}))
                    } else {
                        Ok(json!({"dropped":true,"public":visible(&client,key).await?}))
                    }
                }
                _ => Err(err("not a fixture operation")),
            }
        }
    });
    domain.run().await?;
    Ok(())
}
