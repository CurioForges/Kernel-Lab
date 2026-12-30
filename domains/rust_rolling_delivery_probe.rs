use atelier_sdk::AtelierDomain;
use serde_json::json;
use std::time::Duration;
#[tokio::main]
async fn main()->Result<(),Box<dyn std::error::Error>>{
    let name=std::env::args().nth(1).expect("fixture domain name");
    let d=AtelierDomain::new(&name);
    let client=d.clone();
    d.handler("drive",json!({"purpose":"Native Rust SDK rolling delivery witness","version":1,"messages":[{"message_type":"Drive","params_schema":{"const":{}},"data_schema":{"type":"object"},"result_schema":{"type":"object"},"example":{"params":{},"data":{},"result":{}}}]}),move|msg|{
        let client=client.clone();
        async move{
            let target=msg.data["target"].as_str().expect("fixture target");
            let id=client.send(target,"Work",json!({}),msg.data["input"].clone(),Some(Duration::from_secs(6))).await?;
            let reply=client.wait_result(&id,Some(Duration::from_secs(8))).await?;
            Ok(json!({"sent_id":id,"result":reply}))
        }
    });
    d.run().await?;
    Ok(())
}
