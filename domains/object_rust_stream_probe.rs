use atelier_sdk::{AtelierDomain, DomainExecutionFailed};
use serde_json::json;
use tokio::io::{AsyncReadExt, AsyncWriteExt};

const CHUNK: usize = 256 * 1024;

fn expected_byte(block: usize, offset: usize) -> u8 {
    ((block * 67 + (block / 256) * 41 + offset * 11 + 5) % 256) as u8
}

fn err(value: impl std::fmt::Display) -> DomainExecutionFailed {
    DomainExecutionFailed(json!({"reason": value.to_string()}))
}

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let owner = std::env::args().nth(1).ok_or("missing owner")?;
    let domain = AtelierDomain::new(&owner);
    let client = domain.clone();
    domain.handler("measure", json!({
        "purpose":"Stream one exact Rust VFS fixture","version":1,"messages":[{
        "message_type":"ObjectSize","params_schema":{"const":{}},
        "data_schema":{"type":"object","required":["size"],"properties":{"size":{"enum":[0,8388608,268435456]}},"additionalProperties":false},
        "result_schema":{"type":"object"},"example":{"params":{},"data":{"size":0},"result":{}}
    }]}), move |msg| {
        let client = client.clone();
        async move {
            let size = msg.data["size"].as_u64().filter(|n| matches!(n, 0 | 8388608 | 268435456))
                .ok_or_else(|| err("unsupported fixture size"))? as usize;
            let key = format!("stream-{size}.bin");
            let mut buf = vec![0u8; CHUNK];
            let (path, mut file) = client.new_staging_file().await?;
            let mut written = 0;
            for block in 0..size/CHUNK {
                let pattern: [u8; 256] = std::array::from_fn(|i| expected_byte(block, i));
                for part in buf.chunks_exact_mut(256) {
                    part.copy_from_slice(&pattern);
                }
                file.write_all(&buf).await.map_err(err)?;
                written += CHUNK;
            }
            file.flush().await.map_err(err)?;
            file.sync_all().await.map_err(err)?;
            drop(file);
            let metadata = client.put_object(&key, &path).await?;
            let mut input = client.open_vfs(&key, None).await?;
            let mut read = 0;
            for block in 0..size/CHUNK {
                input.read_exact(&mut buf).await.map_err(err)?;
                let pattern: [u8; 256] = std::array::from_fn(|i| expected_byte(block, i));
                if let Some(i) = buf.chunks_exact(256).position(|part| part != pattern) {
                    return Err(err(format!("read mismatch at {}", read + i * 256)));
                }
                read += CHUNK;
            }
            if input.read(&mut buf[..1]).await.map_err(err)? != 0 {
                return Err(err("unexpected trailing bytes"));
            }
            Ok(json!({"written":written,"read":read,"metadata":[metadata["owner"],metadata["virtual_path"],metadata["size"]]}))
        }
    });
    domain.run().await?;
    Ok(())
}
