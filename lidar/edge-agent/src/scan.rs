//! What a scan result must look like. Anything else is turned away.
use serde::{Deserialize, Serialize};
use std::collections::HashSet;
use uuid::Uuid;

#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "UPPERCASE")]
pub enum State {
    Occupied,
    Empty,
    Unknown,
}

#[derive(Debug, Serialize, Deserialize)]
pub struct Slot {
    pub id: String,
    pub state: State,
    pub fill: Option<f64>, // None = we could not measure it
    pub hidden: f64,
    pub dots: u64,
}

#[derive(Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Scan {
    pub schema_version: String,
    pub scan_id: String,
    pub scanned_at: String,
    pub source_id: String,
    pub cell_id: String,
    pub simulated: bool,
    pub slots: Vec<Slot>,
}

impl Scan {
    /// Read a scan from text, refusing anything broken or incomplete.
    pub fn parse(text: &str) -> Result<Scan, String> {
        let scan: Scan = serde_json::from_str(text).map_err(|e| e.to_string())?;
        scan.check()?;
        Ok(scan)
    }

    fn check(&self) -> Result<(), String> {
        if self.schema_version != "zebline.lidar.scan.v1" {
            return Err(format!("unexpected schema {}", self.schema_version));
        }
        for (name, value) in [
            ("scan_id", &self.scan_id),
            ("scanned_at", &self.scanned_at),
            ("source_id", &self.source_id),
            ("cell_id", &self.cell_id),
        ] {
            if value.is_empty() || value.len() > 128 {
                return Err(format!("{name} is empty or too long"));
            }
        }
        if self.slots.is_empty() || self.slots.len() > 500 {
            return Err("a scan needs 1 to 500 slots".into());
        }
        let mut seen = HashSet::new();
        for slot in &self.slots {
            if !seen.insert(&slot.id) {
                return Err(format!("slot {} appears twice", slot.id));
            }
            let in_range = |v: f64| (0.0..=1.0).contains(&v);
            let fill_ok = match (slot.state, slot.fill) {
                (State::Unknown, fill) => fill.is_none(), // never guess
                (State::Empty, fill) => fill == Some(0.0),
                (State::Occupied, fill) => fill.map_or(true, in_range),
            };
            if !fill_ok || !in_range(slot.hidden) {
                return Err(format!("slot {} has impossible values", slot.id));
            }
        }
        Ok(())
    }

    /// The same scan always gets the same ID, so a repeat can be recognised.
    pub fn event_id(&self) -> String {
        let name = format!("{}\n{}", self.source_id, self.scan_id);
        Uuid::new_v5(&Uuid::NAMESPACE_URL, name.as_bytes()).to_string()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn text(state: &str, fill: &str) -> String {
        format!(
            r#"{{"schema_version":"zebline.lidar.scan.v1","scan_id":"s1","scanned_at":"2026-12-25T03:00:00Z",
            "source_id":"sim","cell_id":"cell01","simulated":true,
            "slots":[{{"id":"R1C1","state":"{state}","fill":{fill},"hidden":0.1,"dots":9}}]}}"#
        )
    }

    #[test]
    fn accepts_good_scans() {
        for (state, fill) in [("OCCUPIED", "0.5"), ("OCCUPIED", "null"), ("EMPTY", "0"), ("UNKNOWN", "null")] {
            assert!(Scan::parse(&text(state, fill)).is_ok(), "{state} {fill}");
        }
    }

    #[test]
    fn refuses_bad_scans() {
        for (state, fill) in [("MAYBE", "0.5"), ("OCCUPIED", "1.5"), ("EMPTY", "0.4"), ("UNKNOWN", "0.4")] {
            assert!(Scan::parse(&text(state, fill)).is_err(), "{state} {fill}");
        }
        assert!(Scan::parse("{\"scan_id\":").is_err()); // cut off half way
    }

    #[test]
    fn same_scan_same_id() {
        let a = Scan::parse(&text("EMPTY", "0")).unwrap();
        let b = Scan::parse(&text("EMPTY", "0")).unwrap();
        let c = Scan::parse(&text("EMPTY", "0").replace("s1", "s2")).unwrap();
        assert_eq!(a.event_id(), b.event_id());
        assert_ne!(a.event_id(), c.event_id());
    }
}
