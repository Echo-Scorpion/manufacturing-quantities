//! Strict read-only boundary for v1 decisions. Use [read] on the original JSON.
//! No unit inference, pack calculation or purchase authority lives here.
use serde::{Deserialize, Serialize};
mod numbers;

pub const MAX_COUNT: u64 = 9_007_199_254_740_991;

#[derive(Debug, Clone, PartialEq, Eq, Deserialize, Serialize)]
#[serde(tag = "status", rename_all = "snake_case", deny_unknown_fields)]
pub enum Decision {
    Sized {
        version: String,
        required: String,
        whole_packs: u64,
        order_packs: u64,
        received: String,
        overage: String,
    },
    Adjusted {
        exact: String,
        display: String,
    },
    Review {
        code: Reason,
    },
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Reason {
    NegativeDemand,
    UnknownUnit,
    DimensionMismatch,
    MissingConversion,
    MissingTerms,
    AmbiguousTerms,
    QuantityOutOfRange,
}

/// Decode one canonical v1 result. This checks the wire profile only.
pub fn read(text: &str) -> Result<Decision, String> {
    if text.len() > 1_048_576 {
        return Err("decision exceeds 1 MiB".into());
    }
    let decision: Decision = serde_json::from_str(text).map_err(|error| error.to_string())?;
    match &decision {
        Decision::Sized {
            version,
            required,
            whole_packs,
            order_packs,
            received,
            overage,
        } => {
            if !(1..=128).contains(&version.chars().count())
                || version.trim_matches(' ') != version
                || version.chars().any(char::is_control)
            {
                return Err("invalid version".into());
            }
            if order_packs < whole_packs
                || *order_packs > MAX_COUNT
                || (*whole_packs == 0) != (*order_packs == 0)
            {
                return Err("invalid pack count".into());
            }
            for value in [required, received, overage] {
                if !numbers::exact(value, false) {
                    return Err("invalid stock quantity".into());
                }
            }
            let zero = *order_packs == 0;
            if zero != (required == "0") || zero != (received == "0") || (zero && overage != "0") {
                return Err("inconsistent zero demand".into());
            }
        }
        Decision::Adjusted { exact, display } => {
            if !numbers::exact(exact, true) || !numbers::display(display) {
                return Err("invalid adjustment".into());
            }
        }
        Decision::Review { .. } => {}
    }
    Ok(decision)
}
