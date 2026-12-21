use crate::Job;
use crate::TranslationProfile;
use crate::project::{LEGACY_PROJECT_ID, LEGACY_PROJECT_NAME, Project, ProjectUpdatePolicy};
use anyhow::{Context, Result, ensure};
use rusqlite::{Connection, OptionalExtension, TransactionBehavior, params};
use std::{
    path::{Path, PathBuf},
    time::{Duration, SystemTime, UNIX_EPOCH},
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
            let now = i64::try_from(
                SystemTime::now()
                    .duration_since(UNIX_EPOCH)
                    .unwrap_or_default()
                    .as_secs(),
            )
            .unwrap_or(0);
            let has_legacy: bool = migration.query_row(
                "SELECT EXISTS(SELECT 1 FROM jobs WHERE project_id IS NULL)",
                [],
                |row| row.get(0),
            )?;
            if has_legacy {
                migration.execute(
                    "INSERT OR IGNORE INTO projects(id,name,genre,default_voice,update_policy,use_subtitles,use_vision_refs,notes,created_at,updated_at)
                     VALUES (?1,?2,?3,?4,?5,1,1,?6,?7,?7)",
                    params![
                        LEGACY_PROJECT_ID,
                        LEGACY_PROJECT_NAME,
                        "auto",
                        "hai-dang",
                        ProjectUpdatePolicy::AutoMergeSafe.as_str(),
                        "Tự động gom các video đã xử lý trước khi nâng cấp lên hệ thống Project.",
                        now,
                    ],
                )?;
                migration.execute(
                    "UPDATE jobs SET project_id=?1 WHERE project_id IS NULL",
                    [LEGACY_PROJECT_ID],
                )?;
            }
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

    pub fn jobs_for_project(&self, project_id: &str) -> Result<Vec<Job>> {
        let db = self.connect()?;
        let mut query = db.prepare(
            "SELECT snapshot FROM jobs
             WHERE project_id=?1 OR (?1=?2 AND project_id IS NULL)
             ORDER BY COALESCE(episode_order, 0) ASC, id ASC",
        )?;
        let snapshots = query.query_map(params![project_id, LEGACY_PROJECT_ID], |row| {
            row.get::<_, String>(0)
        })?;
        snapshots
            .map(|row| Ok(serde_json::from_str(&row?)?))
            .collect()
    }

    pub fn list_projects(&self) -> Result<Vec<Project>> {
        let db = self.connect()?;
        let mut query = db.prepare(
            "SELECT id,name,genre,default_voice,update_policy,use_subtitles,use_vision_refs,notes,created_at,updated_at
             FROM projects WHERE archived=0 ORDER BY updated_at DESC, created_at DESC, id DESC",
        )?;
        let rows = query.query_map([], row_to_project)?;
        rows.collect::<rusqlite::Result<Vec<_>>>()
            .map_err(Into::into)
    }

    pub fn get_project(&self, id: &str) -> Result<Option<Project>> {
        let db = self.connect()?;
        db.query_row(
            "SELECT id,name,genre,default_voice,update_policy,use_subtitles,use_vision_refs,notes,created_at,updated_at
             FROM projects WHERE id=?1",
            [id],
            row_to_project,
        )
        .optional()
        .map_err(Into::into)
    }

    pub fn save_project(&self, project: &Project) -> Result<()> {
        let genre = serde_json::to_value(project.genre)?;
        let genre_str = genre.as_str().unwrap_or("auto");
        self.connect()?.execute(
            "INSERT INTO projects(id,name,genre,default_voice,update_policy,use_subtitles,use_vision_refs,notes,created_at,updated_at)
             VALUES (?1,?2,?3,?4,?5,?6,?7,?8,?9,?10)
             ON CONFLICT(id) DO UPDATE SET
               name=excluded.name,
               genre=excluded.genre,
               default_voice=excluded.default_voice,
               update_policy=excluded.update_policy,
               use_subtitles=excluded.use_subtitles,
               use_vision_refs=excluded.use_vision_refs,
               notes=excluded.notes,
               updated_at=excluded.updated_at",
            params![
                project.id,
                project.name,
                genre_str,
                project.default_voice,
                project.update_policy.as_str(),
                i64::from(project.use_subtitles),
                i64::from(project.use_vision_refs),
                project.notes,
                i64::try_from(project.created_at)?,
                i64::try_from(project.updated_at)?,
            ],
        )?;
        Ok(())
    }

    pub fn adopt_legacy_jobs(&self) -> Result<bool> {
        let mut db = self.connect()?;
        let tx = db.transaction_with_behavior(TransactionBehavior::Immediate)?;
        let has_legacy: bool = tx.query_row(
            "SELECT EXISTS(SELECT 1 FROM jobs WHERE project_id IS NULL)",
            [],
            |row| row.get(0),
        )?;
        if !has_legacy {
            return Ok(false);
        }
        let now = i64::try_from(
            SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .unwrap_or_default()
                .as_secs(),
        )
        .unwrap_or(0);
        tx.execute(
            "INSERT OR IGNORE INTO projects(id,name,genre,default_voice,update_policy,use_subtitles,use_vision_refs,notes,created_at,updated_at,archived)
             VALUES (?1,?2,?3,?4,?5,1,1,?6,?7,?7,0)",
            params![
                LEGACY_PROJECT_ID,
                LEGACY_PROJECT_NAME,
                "auto",
                "hai-dang",
                ProjectUpdatePolicy::AutoMergeSafe.as_str(),
                "Tự động gom các video đã xử lý trước khi nâng cấp lên hệ thống Project.",
                now,
            ],
        )?;
        tx.execute(
            "UPDATE projects SET archived=0 WHERE id=?1",
            [LEGACY_PROJECT_ID],
        )?;
        tx.execute(
            "UPDATE jobs SET project_id=?1 WHERE project_id IS NULL",
            [LEGACY_PROJECT_ID],
        )?;
        tx.commit()?;
        Ok(true)
    }

    pub fn project_is_visible(&self, id: &str) -> Result<bool> {
        Ok(self.connect()?.query_row(
            "SELECT EXISTS(SELECT 1 FROM projects WHERE id=?1 AND archived=0)",
            [id],
            |row| row.get(0),
        )?)
    }

    pub fn rename_project(&self, id: &str, name: &str, updated_at: u64) -> Result<()> {
        let rows = self.connect()?.execute(
            "UPDATE projects SET name=?2,updated_at=?3 WHERE id=?1 AND archived=0",
            params![id, name, i64::try_from(updated_at)?],
        )?;
        ensure!(rows == 1, "Không tìm thấy Project trong thư viện");
        Ok(())
    }

    pub fn archive_project(&self, id: &str) -> Result<()> {
        let rows = self.connect()?.execute(
            "UPDATE projects SET archived=1 WHERE id=?1 AND archived=0",
            [id],
        )?;
        ensure!(rows == 1, "Không tìm thấy Project trong thư viện");
        Ok(())
    }

    pub fn project_cover(&self, id: &str) -> Result<Option<Vec<u8>>> {
        Ok(self
            .connect()?
            .query_row("SELECT cover FROM projects WHERE id=?1", [id], |row| {
                row.get(0)
            })
            .optional()?
            .flatten())
    }

    pub fn set_project_cover(&self, id: &str, cover: Option<&[u8]>) -> Result<()> {
        let rows = self.connect()?.execute(
            "UPDATE projects SET cover=?2 WHERE id=?1 AND archived=0",
            params![id, cover],
        )?;
        ensure!(rows == 1, "Không tìm thấy Project trong thư viện");
        Ok(())
    }
}

fn row_to_project(row: &rusqlite::Row<'_>) -> rusqlite::Result<Project> {
    let genre_str: String = row.get(2)?;
    let genre: TranslationProfile =
        serde_json::from_value(serde_json::Value::String(genre_str)).unwrap_or_default();
    let policy_str: String = row.get(4)?;
    Ok(Project {
        id: row.get(0)?,
        name: row.get(1)?,
        genre,
        default_voice: row.get(3)?,
        update_policy: ProjectUpdatePolicy::from_storage(&policy_str),
        use_subtitles: row.get::<_, i64>(5)? != 0,
        use_vision_refs: row.get::<_, i64>(6)? != 0,
        notes: row.get(7)?,
        created_at: u64::try_from(row.get::<_, i64>(8)?).unwrap_or(0),
        updated_at: u64::try_from(row.get::<_, i64>(9)?).unwrap_or(0),
    })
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
         project_id=COALESCE(excluded.project_id, jobs.project_id), episode_order=excluded.episode_order, snapshot=excluded.snapshot"
    } else {
        "INSERT INTO jobs(id,source,output,voice,status,checkpoint_at,elapsed_ms,stage_elapsed_ms,project_id,episode_order,snapshot)
         VALUES (?1,?2,?3,?4,?5,?6,?7,?8,?9,?10,?11) ON CONFLICT(id) DO UPDATE
         SET status=excluded.status, checkpoint_at=excluded.checkpoint_at,
         elapsed_ms=excluded.elapsed_ms, stage_elapsed_ms=excluded.stage_elapsed_ms,
         project_id=COALESCE(excluded.project_id, jobs.project_id), episode_order=excluded.episode_order, snapshot=excluded.snapshot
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
    fn migrates_and_archives_legacy_project_without_losing_jobs() {
        let root = std::env::temp_dir().join(format!(
            "pha-ngu-store-v4-{}-{}",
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
                     snapshot TEXT NOT NULL, elapsed_ms INTEGER, stage_elapsed_ms TEXT
                 );
                 INSERT INTO jobs(id,source,output,voice,status,checkpoint_at,snapshot)
                 VALUES ('old-1','a.mp4','b.mp4','hai-dang','Complete',1,'{\"id\":\"old-1\",\"source\":\"a.mp4\",\"output\":\"b.mp4\",\"status\":\"Complete\",\"stage\":\"Export\",\"progress\":1.0,\"message\":\"done\",\"checkpoint_at\":1,\"source_length\":1,\"source_modified\":1}');
                 PRAGMA user_version = 3;",
            )
            .unwrap();
        }
        let store = Store::initialize(&root).unwrap();
        let projects = store.list_projects().unwrap();
        assert_eq!(projects.len(), 1);
        assert_eq!(projects[0].id, LEGACY_PROJECT_ID);
        let legacy_jobs = store.jobs_for_project(LEGACY_PROJECT_ID).unwrap();
        assert_eq!(legacy_jobs.len(), 1);
        assert_eq!(legacy_jobs[0].id, "old-1");
        assert!(store.project_cover(LEGACY_PROJECT_ID).unwrap().is_none());

        store
            .rename_project(LEGACY_PROJECT_ID, "Phim cũ", 100)
            .unwrap();
        store
            .set_project_cover(LEGACY_PROJECT_ID, Some(b"cover"))
            .unwrap();
        let reopened = Store::initialize(&root).unwrap();
        assert_eq!(reopened.list_projects().unwrap()[0].name, "Phim cũ");
        assert_eq!(
            reopened
                .project_cover(LEGACY_PROJECT_ID)
                .unwrap()
                .as_deref(),
            Some(b"cover".as_slice())
        );
        reopened.archive_project(LEGACY_PROJECT_ID).unwrap();
        assert!(!reopened.project_is_visible(LEGACY_PROJECT_ID).unwrap());
        assert!(reopened.list_projects().unwrap().is_empty());
        assert!(
            reopened
                .rename_project(LEGACY_PROJECT_ID, "Ẩn", 101)
                .is_err()
        );
        assert!(reopened.set_project_cover(LEGACY_PROJECT_ID, None).is_err());
        assert_eq!(
            reopened.jobs_for_project(LEGACY_PROJECT_ID).unwrap()[0].id,
            "old-1"
        );
        assert_eq!(reopened.history().unwrap().len(), 1);
        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn adopts_legacy_jobs_idempotently_and_keeps_archived_when_no_orphans() {
        let root = std::env::temp_dir().join(format!(
            "pha-ngu-store-adopt-{}-{}",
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
                     snapshot TEXT NOT NULL, elapsed_ms INTEGER, stage_elapsed_ms TEXT,
                     project_id TEXT, episode_order INTEGER
                 );
                 CREATE TABLE projects (
                     id TEXT PRIMARY KEY, name TEXT NOT NULL, genre TEXT NOT NULL,
                     default_voice TEXT NOT NULL, update_policy TEXT NOT NULL,
                     use_subtitles INTEGER NOT NULL, use_vision_refs INTEGER NOT NULL,
                     notes TEXT NOT NULL, created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL
                 );
                 INSERT INTO jobs(id,source,output,voice,status,checkpoint_at,snapshot)
                 VALUES ('500-1','tap-le.mp4','tap-le-out.mp4','hai-dang','Paused',1,
                         '{\"id\":\"500-1\",\"source\":\"tap-le.mp4\",\"output\":\"tap-le-out.mp4\",\"status\":\"Paused\",\"stage\":\"Translate\",\"progress\":0.5,\"message\":\"Đã tạm dừng\",\"checkpoint_at\":1,\"full_source\":true,\"source_length\":1,\"source_modified\":1}');
                 PRAGMA user_version = 4;",
            )
            .unwrap();
        }

        let store = Store::initialize(&root).unwrap();
        assert!(store.adopt_legacy_jobs().unwrap());
        assert!(!store.adopt_legacy_jobs().unwrap());
        let projects = store.list_projects().unwrap();
        assert_eq!(projects.len(), 1);
        assert_eq!(projects[0].id, LEGACY_PROJECT_ID);
        let jobs = store.jobs_for_project(LEGACY_PROJECT_ID).unwrap();
        assert_eq!(jobs.len(), 1);
        assert_eq!(jobs[0].id, "500-1");

        // Re-importing the checkpoint JSON without project_id must not clear the adopted project_id.
        let orphan: Job = serde_json::from_str(
            r#"{"id":"500-1","source":"tap-le.mp4","output":"tap-le-out.mp4","status":"Paused","stage":"Translate","progress":0.5,"message":"Đã tạm dừng","checkpoint_at":1,"full_source":true,"source_length":1,"source_modified":1}"#,
        )
        .unwrap();
        store.import(&[orphan]).unwrap();
        let pid: Option<String> = store
            .connect()
            .unwrap()
            .query_row("SELECT project_id FROM jobs WHERE id='500-1'", [], |r| {
                r.get(0)
            })
            .unwrap();
        assert_eq!(pid.as_deref(), Some(LEGACY_PROJECT_ID));

        // Archiving the legacy project stays archived on reopen when no new orphan jobs exist.
        store.archive_project(LEGACY_PROJECT_ID).unwrap();
        assert!(!store.adopt_legacy_jobs().unwrap());
        assert!(!store.project_is_visible(LEGACY_PROJECT_ID).unwrap());
        let _ = std::fs::remove_dir_all(&root);
    }
}
