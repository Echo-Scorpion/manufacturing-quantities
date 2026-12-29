use std::io::{self, BufRead, Write};

fn main() -> Result<(), String> {
    let mut out = io::BufWriter::new(io::stdout().lock());
    for (index, line) in io::stdin().lock().lines().enumerate() {
        let row = line.map_err(|e| e.to_string())?;
        let decision =
            quantity_wire::read(&row).map_err(|e| format!("row {}: {}", index + 1, e))?;
        serde_json::to_writer(&mut out, &decision).map_err(|e| e.to_string())?;
        writeln!(out).map_err(|e| e.to_string())?;
    }
    out.flush().map_err(|e| e.to_string())
}
