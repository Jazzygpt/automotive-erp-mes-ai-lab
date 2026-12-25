//! The logbook: every result is written to disk before we try to send it.
use rusqlite::{params, Connection, OptionalExtension, Result};
use std::path::Path;

pub enum Saved {
    New,
    AlreadyHave,
    Conflict, // same ID but different contents: never overwrite
}

pub struct Outbox {
    db: Connection,
}

impl Outbox {
    pub fn open(path: &Path) -> Result<Outbox> {
        let db = Connection::open(path)?;
        db.pragma_update(None, "journal_mode", "WAL")?;
        db.pragma_update(None, "synchronous", "FULL")?; // on disk before we carry on
        db.execute_batch(
            "CREATE TABLE IF NOT EXISTS events (
                seq       INTEGER PRIMARY KEY AUTOINCREMENT,
                id        TEXT NOT NULL UNIQUE,
                event     TEXT NOT NULL,
                confirmed INTEGER NOT NULL DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS events_waiting ON events(confirmed, seq);",
        )?;
        Ok(Outbox { db })
    }

    pub fn save(&self, id: &str, event: &str) -> Result<Saved> {
        let added = self.db.execute(
            "INSERT INTO events(id, event) VALUES (?1, ?2) ON CONFLICT(id) DO NOTHING",
            params![id, event],
        )?;
        if added == 1 {
            return Ok(Saved::New);
        }
        let old: String =
            self.db.query_row("SELECT event FROM events WHERE id = ?1", [id], |r| r.get(0))?;
        Ok(if old == event { Saved::AlreadyHave } else { Saved::Conflict })
    }

    /// Oldest results still waiting for a signature.
    pub fn waiting(&self, limit: u32) -> Result<Vec<(String, String)>> {
        let mut query = self
            .db
            .prepare_cached("SELECT id, event FROM events WHERE confirmed = 0 ORDER BY seq LIMIT ?1")?;
        let rows = query.query_map([limit], |r| Ok((r.get(0)?, r.get(1)?)))?;
        rows.collect()
    }

    /// Mark as delivered. Returns false if it was unknown or already marked.
    pub fn confirm(&self, id: &str) -> Result<bool> {
        let changed = self
            .db
            .execute("UPDATE events SET confirmed = 1 WHERE id = ?1 AND confirmed = 0", [id])?;
        Ok(changed == 1)
    }

    pub fn count_waiting(&self) -> Result<i64> {
        self.db
            .query_row("SELECT COUNT(*) FROM events WHERE confirmed = 0", [], |r| r.get(0))
            .optional()
            .map(|n| n.unwrap_or(0))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn keeps_results_until_confirmed() {
        let box_ = Outbox::open(Path::new(":memory:")).unwrap();
        assert!(matches!(box_.save("a", "1").unwrap(), Saved::New));
        assert!(matches!(box_.save("a", "1").unwrap(), Saved::AlreadyHave));
        assert!(matches!(box_.save("a", "2").unwrap(), Saved::Conflict));
        assert_eq!(box_.waiting(10).unwrap(), vec![("a".into(), "1".into())]);
        assert!(!box_.confirm("other").unwrap());
        assert!(box_.confirm("a").unwrap());
        assert_eq!(box_.count_waiting().unwrap(), 0);
    }
}
