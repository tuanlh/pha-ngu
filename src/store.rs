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
            version <= 5,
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
        if version < 3 {
            migration.execute_batch("ALTER TABLE jobs ADD COLUMN stage_elapsed_ms TEXT;")?;
            migration.pragma_update(None, "user_version", 3)?;
        }
        if version < 4 {
            migration.execute_batch(
                "CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    genre TEXT NOT NULL,
                    default_voice TEXT NOT NULL,
                    update_policy TEXT NOT NULL,
                    use_subtitles INTEGER NOT NULL,
                    use_vision_refs INTEGER NOT NULL,
                    notes TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    updated_at INTEGER NOT NULL
                );
                ALTER TABLE jobs ADD COLUMN project_id TEXT;
                ALTER TABLE jobs ADD COLUMN episode_order INTEGER;",
            )?;
            migration.pragma_update(None, "user_version", 4)?;
        }
        if version < 5 {
            migration.execute_batch(
                "ALTER TABLE projects ADD COLUMN archived INTEGER NOT NULL DEFAULT 0;
                 ALTER TABLE projects ADD COLUMN cover BLOB;",
            )?;
            migration.pragma_update(None, "user_version", 5)?;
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

    /// The narrator chosen in the settings. It has its own key: the old `voice` / `voice_male` / `voice_female`
    /// keys belonged to the two-voice design, and a stored `hai-dang` there is the old default, not a choice.
    pub fn narrator(&self) -> Result<Option<String>> {
        self.setting("narrator_voice")
    }

    pub fn set_narrator(&self, id: &str) -> Result<()> {
        self.set_setting("narrator_voice", id)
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
    let stage_elapsed = (!job.stage_elapsed_ms.is_empty())
        .then(|| serde_json::to_string(&job.stage_elapsed_ms))
        .transpose()?;
    let query = if update {
        "INSERT INTO jobs(id,source,output,voice,status,checkpoint_at,elapsed_ms,stage_elapsed_ms,project_id,episode_order,snapshot)
         VALUES (?1,?2,?3,?4,?5,?6,?7,?8,?9,?10,?11)
         ON CONFLICT(id) DO UPDATE SET source=excluded.source, output=excluded.output,
         voice=excluded.voice, status=excluded.status, checkpoint_at=excluded.checkpoint_at,
         elapsed_ms=excluded.elapsed_ms, stage_elapsed_ms=excluded.stage_elapsed_ms,
         project_id=COALESCE(excluded.project_id, jobs.project_id), episode_order=COALESCE(excluded.episode_order, jobs.episode_order), snapshot=excluded.snapshot"
    } else {
        "INSERT INTO jobs(id,source,output,voice,status,checkpoint_at,elapsed_ms,stage_elapsed_ms,project_id,episode_order,snapshot)
         VALUES (?1,?2,?3,?4,?5,?6,?7,?8,?9,?10,?11) ON CONFLICT(id) DO UPDATE
         SET status=excluded.status, checkpoint_at=excluded.checkpoint_at,
         elapsed_ms=excluded.elapsed_ms, stage_elapsed_ms=excluded.stage_elapsed_ms,
         project_id=COALESCE(excluded.project_id, jobs.project_id), episode_order=COALESCE(excluded.episode_order, jobs.episode_order), snapshot=excluded.snapshot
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
            stage_elapsed,
            job.project_id.as_deref(),
            job.episode_order.map(i64::from),
            serde_json::to_string(job)?,
        ],
    )?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::BTreeMap;

    #[test]
    fn migrates_v2_database_and_persists_stage_elapsed_ms() {
        let root = std::env::temp_dir().join(format!(
            "pha-ngu-store-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        std::fs::create_dir_all(&root).unwrap();
        let db_path = root.join("pha-ngu.sqlite3");
        {
            let db = Connection::open(&db_path).unwrap();
            db.execute_batch(
                "CREATE TABLE settings (name TEXT PRIMARY KEY, value TEXT NOT NULL);
                 CREATE TABLE jobs (
                     id TEXT PRIMARY KEY, source TEXT NOT NULL, output TEXT NOT NULL,
                     voice TEXT NOT NULL, status TEXT NOT NULL, checkpoint_at INTEGER NOT NULL,
                     snapshot TEXT NOT NULL, elapsed_ms INTEGER
                 );
                 PRAGMA user_version = 2;",
            )
            .unwrap();
        }
        let store = Store::initialize(&root).unwrap();
        let mut stages = BTreeMap::new();
        stages.insert("translate".to_string(), 12345_u64);
        let job: Job = serde_json::from_value(serde_json::json!({
            "id": "job-1", "source": "s.mp4", "output": "o.mp4",
            "status": "Complete", "stage": "Export", "progress": 1.0,
            "message": "done", "checkpoint_at": 10, "elapsed_ms": 12345,
            "stage_elapsed_ms": stages, "source_length": 1, "source_modified": 1
        }))
        .unwrap();
        store.save(&job).unwrap();

        let loaded = store.job("job-1").unwrap().unwrap();
        assert_eq!(
            loaded.stage_elapsed_ms.get("translate").copied(),
            Some(12345)
        );
        let raw: Option<String> = store
            .connect()
            .unwrap()
            .query_row(
                "SELECT stage_elapsed_ms FROM jobs WHERE id='job-1'",
                [],
                |r| r.get(0),
            )
            .unwrap();
        assert_eq!(raw.as_deref(), Some("{\"translate\":12345}"));
        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn old_metadata_survives_reopen_and_standalone_jobs_stay_unassigned() {
        let root = std::env::temp_dir().join(format!("pha-ngu-legacy-data-{}", std::process::id()));
        std::fs::create_dir_all(&root).unwrap();
        let store = Store::initialize(&root).unwrap();
        let db = store.connect().unwrap();
        db.execute_batch("INSERT INTO projects VALUES('old','Tên cũ','auto','test','manual',1,1,'ghi chú',1,1,1,X'CAFE')").unwrap();
        let mut job: Job=serde_json::from_value(serde_json::json!({
            "id":"1","source":"a.mp4","output":"b.mp4","voice":"test","status":"Paused","stage":"Translate",
            "progress":0.4,"message":"test","checkpoint_at":1,"source_length":1,"source_modified":1,
            "project_id":"old","episode_order":7,"project_sync_pending":true
        })).unwrap();
        store.save(&job).unwrap();
        job.id = "2".into();
        job.project_id = None;
        job.episode_order = None;
        store.save(&job).unwrap();
        let reopened = Store::initialize(&root).unwrap();
        assert_eq!(reopened.history().unwrap().len(), 2);
        let old = reopened.job("1").unwrap().unwrap();
        assert_eq!(old.project_id.as_deref(), Some("old"));
        assert_eq!(old.episode_order, Some(7));
        assert!(reopened.job("2").unwrap().unwrap().project_id.is_none());
        assert_eq!(db.query_row("SELECT COUNT(*) FROM projects WHERE archived=1 AND notes='ghi chú' AND cover=X'CAFE'",[],|r|r.get::<_,i64>(0)).unwrap(),1);
        drop(db);
        std::fs::remove_dir_all(root).unwrap();
    }
}
