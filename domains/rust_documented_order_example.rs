use atelier_sdk::AtelierDomain;
use serde_json::json;
#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let d = AtelierDomain::new("order");
    d.handler("echo", json!({
        "purpose": "Echo JSON",
        "version": 1,
        "messages": [{
            "message_type": "echo",
            "params_schema": {"const": {}},
            "data_schema": true,
            "result_schema": {"type": "object", "required": ["echo"]},
            "example": {"params": {}, "data": {"text": "hello"}, "result": {"echo": {"text": "hello"}}}
        }]
    }), |msg| async move { Ok(json!({"echo": msg.data})) });
    d.run().await?;
    Ok(())
}
