use atelier_sdk::AtelierDomain;
use serde_json::json;
use std::time::Duration;

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let domain = AtelierDomain::new("c4sender");
    let client = domain.clone();
    domain.handler("prepare", json!({"purpose":"Create ordinary source-owned fixture","version":1,"messages":[{"message_type":"Prepare","params_schema":{"const":{}},"data_schema":{"const":{}},"result_schema":{"type":"object"},"example":{"params":{},"data":{},"result":{}}}]}), move |_| {
        let client = client.clone();
        async move {
            let bytes = (0..256).map(|x|x as u8).collect::<Vec<_>>().repeat(4096);
            let meta = client.write_vfs("shared.bin",&bytes).await?;
            Ok(json!({"owner":meta["owner"],"path":meta["virtual_path"],"size":meta["size"]}))
        }
    });
    let client = domain.clone();
    domain.handler("transfer",json!({"purpose":"Send own ordinary reference to three registered fixture consumers","version":1,"messages":[{"message_type":"Transfer","params_schema":{"const":{}},"data_schema":{"const":{}},"result_schema":{"type":"object"},"example":{"params":{},"data":{},"result":{}}}]}),move |_| {
        let client = client.clone();
        async move {
            let reference = client.file_reference("shared.bin",None);
            let mut results = Vec::new();
            for target in ["pyfiles.receive","nodereceiver.receive","c4receiver.receive"] {
                let mid = client.send(target,"Receive",json!({}),json!({"files":[{"ref":reference}]}),Some(Duration::from_secs(15))).await?;
                let reply = client.wait_result(&mid,Some(Duration::from_secs(15))).await?;
                results.push(json!({"sent_id":mid,"result":reply}));
            }
            Ok(json!({"results":results}))
        }
    });
    domain.run().await?;
    Ok(())
}
