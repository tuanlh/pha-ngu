use crate::Job;
use anyhow::{Context, Result, ensure};
use rusqlite::{Connection, OptionalExtension, TransactionBehavior, params};
use std::{
    path::{Path, PathBuf},
    time::Duration,
};

#[derive(Debug, Clone)]
pub(crate) struct Store(PathBuf);

impl Store {
    pub fn initialize(work: &Path) -> Result<Self> {
        let store = Self(work.join("pha-ngu.sqlite3"));
        let mut db = store.connect()?;
        db.pragma_update(None, "journal_mode", "WAL")?;
        let migration = db.transaction_with_behavior(TransactionBehavior::Immediate)?;
        let version: u32 = migration.pragma_query_value(None, "user_version", |row| row.get(0))?;
        ensure!(
            version <= 2,
            "Cơ sở dữ liệu thuộc phiên bản Phá Ngữ mới hơn"
        );
        if version == 0 {
            migration.execute_batch(
                "CREATE TABLE IF NOT EXISTS settings (
                 name TEXT PRIMARY KEY,
                 value TEXT NOT NULL
             );
             CREATE TABLE IF NOT EXISTS jobs (
                 id TEXT PRIMARY KEY,
                 source TEXT NOT NULL,
                 output TEXT NOT NULL,
                 voice TEXT NOT NULL,
                 status TEXT NOT NULL,
                 checkpoint_at INTEGER NOT NULL,
                 snapshot TEXT NOT NULL
             );",
            )?;
        }
        if version < 2 {
            migration.execute_batch("ALTER TABLE jobs ADD COLUMN elapsed_ms INTEGER;")?;
            migration.pragma_update(None, "user_version", 2)?;
        }
        migration.commit()?;
        Ok(store)
    }

    pub fn path(&self) -> &Path {
        &self.0
    }

    fn connect(&self) -> Result<Connection> {
        let db = Connection::open(&self.0).context("Không thể mở cơ sở dữ liệu Phá Ngữ")?;
        db.busy_timeout(Duration::from_secs(5))?;
        Ok(db)
    }

    pub fn setting(&self, name: &str) -> Result<Option<String>> {
        Ok(self
            .connect()?
            .query_row("SELECT value FROM settings WHERE name=?1", [name], |row| {
                row.get(0)
            })
            .optional()?)
    }

    pub fn set_setting(&self, name: &str, value: &str) -> Result<()> {
        self.connect()?.execute(
            "INSERT INTO settings(name,value) VALUES (?1,?2)
             ON CONFLICT(name) DO UPDATE SET value=excluded.value",
            [name, value],
        )?;
        Ok(())
    }

    pub fn voice(&self) -> Result<Option<String>> {
        self.setting("voice")
    }

    pub fn set_voices(&self, male: &str, female: &str) -> Result<()> {
        let mut db = self.connect()?;
        let tx = db.transaction()?;
        for (name, value) in [
            ("voice_male", male),
            ("voice_female", female),
            ("voice", male),
        ] {
            tx.execute(
                "INSERT INTO settings(name,value) VALUES (?1,?2)
                 ON CONFLICT(name) DO UPDATE SET value=excluded.value",
                [name, value],
            )?;
        }
        tx.commit()?;
        Ok(())
    }

    pub fn save(&self, job: &Job) -> Result<()> {
        write_job(&self.connect()?, job, true)
    }

    pub fn import(&self, jobs: &[Job]) -> Result<()> {
        if jobs.is_empty() {
            return Ok(());
        }
        let mut db = self.connect()?;
        let transaction = db.transaction()?;
        for job in jobs {
            write_job(&transaction, job, false)?;
        }
        transaction.commit()?;
        Ok(())
    }

    pub fn job(&self, id: &str) -> Result<Option<Job>> {
        let snapshot: Option<String> = self
            .connect()?
            .query_row("SELECT snapshot FROM jobs WHERE id=?1", [id], |row| {
                row.get(0)
            })
            .optional()?;
        snapshot
            .map(|json| serde_json::from_str(&json))
            .transpose()
            .map_err(Into::into)
    }

    pub fn history(&self) -> Result<Vec<Job>> {
        let db = self.connect()?;
        let mut query = db.prepare("SELECT snapshot FROM jobs ORDER BY id DESC")?;
        let snapshots = query.query_map([], |row| row.get::<_, String>(0))?;
        snapshots
            .map(|row| Ok(serde_json::from_str(&row?)?))
            .collect()
    }
}

fn write_job(db: &Connection, job: &Job, update: bool) -> Result<()> {
    let query = if update {
        "INSERT INTO jobs(id,source,output,voice,status,checkpoint_at,elapsed_ms,snapshot)
         VALUES (?1,?2,?3,?4,?5,?6,?7,?8)
         ON CONFLICT(id) DO UPDATE SET source=excluded.source, output=excluded.output,
         voice=excluded.voice, status=excluded.status, checkpoint_at=excluded.checkpoint_at,
         elapsed_ms=excluded.elapsed_ms, snapshot=excluded.snapshot"
    } else {
        "INSERT INTO jobs(id,source,output,voice,status,checkpoint_at,elapsed_ms,snapshot)
         VALUES (?1,?2,?3,?4,?5,?6,?7,?8) ON CONFLICT(id) DO UPDATE
         SET status=excluded.status, checkpoint_at=excluded.checkpoint_at,
         elapsed_ms=excluded.elapsed_ms, snapshot=excluded.snapshot
         WHERE excluded.status='Complete' AND
            (jobs.status<>'Complete' OR (jobs.elapsed_ms IS NULL AND excluded.elapsed_ms IS NOT NULL))"
    };
    db.execute(
        query,
        params![
            job.id,
            job.source.to_string_lossy(),
            job.output.to_string_lossy(),
            job.voice,
            serde_json::to_value(job.status)?.as_str(),
            i64::try_from(job.checkpoint_at)?,
            job.elapsed_ms.map(i64::try_from).transpose()?,
            serde_json::to_string(job)?,
        ],
    )?;
    Ok(())
}
