use atelier_sdk::{AtelierDomain, DomainExecutionFailed};
use serde_json::json;
use tokio::io::AsyncReadExt;
fn failed(value: impl std::fmt::Display) -> DomainExecutionFailed {
    DomainExecutionFailed(json!({"reason":value.to_string()}))
}
#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let domain = AtelierDomain::new("c4receiver");
    let client = domain.clone();
    domain.handler("prepare", json!({"purpose":"Publish an ordinary receiver-owned control object","version":1,"messages":[{"message_type":"Prepare","params_schema":{"const":{}},"data_schema":{"const":{}},"result_schema":{"type":"object"},"example":{"params":{},"data":{},"result":{}}}]}), move |_| {
        let client=client.clone();
        async move {
            let meta=client.write_vfs("shared.bin", b"rust-local-control").await?;
            Ok(json!({"owner":meta["owner"],"path":meta["virtual_path"],"size":meta["size"]}))
        }
    });
    let client=domain.clone();
    domain.handler("receive",json!({"purpose":"Read an incoming standard C4 reference explicitly using the Rust SDK","version":1,"messages":[{"message_type":"Receive","params_schema":{"const":{}},"data_schema":{"type":"object"},"result_schema":{"type":"object"},"example":{"params":{},"data":{"files":[{"ref":{"__atelier_file__":{"owner":"c4sender","virtual_path":"shared.bin"}}}]},"result":{}}}]}), move |msg| {
        let client=client.clone();
        async move {
            let reference=&msg.data["files"][0]["ref"];
            let mut remote=client.open_file_reference(reference).await?;
            let mut actual=Vec::new();
            remote.read_to_end(&mut actual).await.map_err(failed)?;
            let expected= (0..256).map(|x|x as u8).collect::<Vec<_>>().repeat(4096);
            if actual!=expected {return Err(failed("received bytes differ from ordinary fixture"))}
            let mut local=client.open_vfs("shared.bin",None).await?;
            let mut own=Vec::new();
            local.read_to_end(&mut own).await.map_err(failed)?;
            if own!=b"rust-local-control" {return Err(failed("receiver-owned file differs"))}
            Ok(json!({"remote_size":actual.len(),"own_size":own.len(),"reference":reference,"exact_match":true}))
        }
    });
    domain.run().await?;
    Ok(())
}
