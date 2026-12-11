//! Fixed authenticated operator channel. Input/output are bounded native frames.
#[cfg(not(windows))]
fn main() {
    eprintln!("gym-review requires Windows");
    std::process::exit(2);
}
#[cfg(windows)]
fn main() {
    if std::env::args_os().len() != 1 {
        eprintln!("gym-review accepts only a bounded request on stdin");
        std::process::exit(2);
    }
    let (tx, rx) = std::sync::mpsc::channel();
    std::thread::spawn(move || {
        let _ = tx.send(exchange());
    });
    match rx.recv_timeout(std::time::Duration::from_secs(5)) {
        Ok(Ok(raw)) => {
            use std::io::Write;
            let stdout = std::io::stdout();
            let mut out = std::io::BufWriter::new(stdout.lock());
            let result = (|| -> std::io::Result<()> {
                write!(out,"{{\"source\":\"EXECUTOR_SERVICE_REVIEW\",\"funded_authority\":false,\"order_submitted\":false,\"raw_reply_hex\":\"")?;
                for byte in raw {
                    write!(out, "{byte:02x}")?;
                }
                writeln!(out, "\"}}")?;
                out.flush()
            })();
            if result.is_err() {
                std::process::exit(2);
            }
        }
        _ => {
            eprintln!("UNACKNOWLEDGED: review may have committed. Inspect the same client identity before any manual retry. No order was submitted by this helper.");
            std::process::exit(2);
        }
    }
}
#[cfg(windows)]
fn exchange() -> Result<Vec<u8>, ()> {
    use exec_ipc::review::*;
    use exec_ipc::review_v2::{ReplyV2, RequestV2};
    use exec_svc::windows_control::exchange_control;
    use std::io::Read;
    let mut input = Vec::new();
    std::io::stdin()
        .take(REQUEST_SIZE as u64 + 1)
        .read_to_end(&mut input)
        .map_err(|_| ())?;
    let request = RequestV2::decode(&input).map_err(|_| ())?;
    let raw = exchange_control::<REPLY_SIZE>(PIPE, &input).map_err(|_| ())?;
    ReplyV2::decode_for(&raw, &request).map_err(|_| ())?;
    Ok(raw.to_vec())
}
