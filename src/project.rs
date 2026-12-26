use anyhow::{Context, Result, ensure};
use serde::{Deserialize, Serialize};
use std::fs::{self, File};
use std::io::Write;
use std::path::{Path, PathBuf};

use crate::TranslationProfile;

pub const LEGACY_PROJECT_ID: &str = "legacy-standalone";
pub const LEGACY_PROJECT_NAME: &str = "Phim lẻ (Lịch sử cũ)";

#[derive(Debug, Copy, Clone, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ProjectUpdatePolicy {
    #[default]
    AutoMergeSafe,
    AskBeforeOverwrite,
    StrictLock,
}

impl ProjectUpdatePolicy {
    pub const ALL: [Self; 3] = [
        Self::AutoMergeSafe,
        Self::AskBeforeOverwrite,
        Self::StrictLock,
    ];

    pub fn label(self) -> &'static str {
        match self {
            Self::AutoMergeSafe => "Tự cập nhật mục mới, giữ nguyên mục đã khóa",
            Self::AskBeforeOverwrite => "Luôn hỏi khi có thay đổi nhân vật / xưng hô cũ",
            Self::StrictLock => "Khóa cứng Bible, chỉ thêm mục hoàn toàn mới",
        }
    }

    pub fn as_str(self) -> &'static str {
        match self {
            Self::AutoMergeSafe => "auto_merge_safe",
            Self::AskBeforeOverwrite => "ask_before_overwrite",
            Self::StrictLock => "strict_lock",
        }
    }

    pub fn from_storage(value: &str) -> Self {
        match value {
            "ask_before_overwrite" => Self::AskBeforeOverwrite,
            "strict_lock" => Self::StrictLock,
            _ => Self::AutoMergeSafe,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Project {
    pub id: String,
    pub name: String,
    #[serde(default)]
    pub genre: TranslationProfile,
    pub default_voice: String,
    #[serde(default)]
    pub update_policy: ProjectUpdatePolicy,
    #[serde(default = "default_true")]
    pub use_subtitles: bool,
    #[serde(default = "default_true")]
    pub use_vision_refs: bool,
    #[serde(default)]
    pub notes: String,
    pub created_at: u64,
    pub updated_at: u64,
}

fn default_true() -> bool {
    true
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct CharacterPortrait {
    pub path: String,
    #[serde(default)]
    pub episode_id: String,
    #[serde(default)]
    pub timestamp_ms: u64,
    #[serde(default)]
    pub source: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct ProjectCharacter {
    pub id: String,
    pub zh: String,
    #[serde(default)]
    pub vi: String,
    #[serde(default)]
    pub aliases: Vec<String>,
    #[serde(default)]
    pub titles: Vec<String>,
    #[serde(default)]
    pub gender: String,
    #[serde(default)]
    pub faction: String,
    #[serde(default)]
    pub tier: String,
    #[serde(default)]
    pub role: String,
    #[serde(default)]
    pub visual_description: String,
    #[serde(default)]
    pub portraits: Vec<CharacterPortrait>,
    #[serde(default)]
    pub first_episode: String,
    #[serde(default)]
    pub last_episode: String,
    #[serde(default)]
    pub locked: bool,
    #[serde(default)]
    pub notes: String,
}

#[derive(Debug, Copy, Clone, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Hierarchy {
    AAboveB,
    #[default]
    Equal,
    BAboveA,
}

impl Hierarchy {
    pub fn label(self) -> &'static str {
        match self {
            Self::AAboveB => "A trên B",
            Self::Equal => "Ngang hàng",
            Self::BAboveA => "B trên A",
        }
    }
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct AddressTerms {
    #[serde(default)]
    pub self_vi: String,
    #[serde(default)]
    pub other_vi: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct ProjectRelationship {
    pub id: String,
    pub char_a_id: String,
    pub char_b_id: String,
    #[serde(default)]
    pub relation_type: String,
    #[serde(default)]
    pub hierarchy: Hierarchy,
    #[serde(default)]
    pub a_to_b: AddressTerms,
    #[serde(default)]
    pub b_to_a: AddressTerms,
    #[serde(default)]
    pub locked: bool,
    #[serde(default)]
    pub evidence_episodes: Vec<String>,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct ProjectGlossary {
    pub zh: String,
    #[serde(default)]
    pub vi: String,
    #[serde(default)]
    pub proper: bool,
    #[serde(default)]
    pub meaning: String,
    #[serde(default)]
    pub locked: bool,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct ProjectHomophoneFix {
    #[serde(default)]
    pub evidence_episodes: Vec<String>,
    pub wrong: String,
    pub right: String,
    #[serde(default)]
    pub count: usize,
    #[serde(default)]
    pub locked: bool,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct EpisodeSummary {
    pub episode_id: String,
    pub title: String,
    pub summary: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct StoryMemory {
    pub rolling_summary: String,
    pub episode_summaries: Vec<EpisodeSummary>,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct PendingConflict {
    #[serde(default)]
    pub evidence_episodes: Vec<String>,
    #[serde(default)]
    pub count: usize,
    pub id: String,
    pub kind: String,
    pub target_label: String,
    pub old_value: String,
    pub new_value: String,
    #[serde(default)]
    pub episode_id: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ProjectBible {
    #[serde(default)]
    pub sync_receipts: Vec<String>,
    #[serde(default)]
    pub e_history: Vec<serde_json::Value>,
    #[serde(default)]
    pub e_summary: String,
    #[serde(default)]
    pub revision: String,
    pub schema_version: u32,
    pub project_id: String,
    pub characters: Vec<ProjectCharacter>,
    pub relationships: Vec<ProjectRelationship>,
    pub glossary: Vec<ProjectGlossary>,
    pub homophone_fixes: Vec<ProjectHomophoneFix>,
    pub story_memory: StoryMemory,
    pub pending_conflicts: Vec<PendingConflict>,
}

impl ProjectBible {
    pub fn empty(project_id: &str) -> Self {
        Self {
            schema_version: 2,
            sync_receipts: Vec::new(),
            e_history: Vec::new(),
            e_summary: String::new(),
            revision: String::new(),
            project_id: project_id.to_string(),
            characters: Vec::new(),
            relationships: Vec::new(),
            glossary: Vec::new(),
            homophone_fixes: Vec::new(),
            story_memory: StoryMemory::default(),
            pending_conflicts: Vec::new(),
        }
    }

    // Reserve a distinct token for each queued save, even before the worker replies.
    pub fn advance_revision(&mut self) -> String {
        use std::sync::atomic::{AtomicU64, Ordering};
        use std::time::{SystemTime, UNIX_EPOCH};
        static SEQ: AtomicU64 = AtomicU64::new(0);
        let now = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap_or_default()
            .as_nanos();
        let token = format!(
            "{}-{now}-{}",
            std::process::id(),
            SEQ.fetch_add(1, Ordering::Relaxed)
        );
        std::mem::replace(&mut self.revision, token)
    }

    pub fn resolve_conflict(&mut self, idx: usize, keep_old: bool) {
        let conflict = self.pending_conflicts.remove(idx);
        if conflict.kind == "dong_am"
            && let Some(fix) = self
                .homophone_fixes
                .iter_mut()
                .find(|f| f.wrong == conflict.target_label)
        {
            if !keep_old {
                fix.right = conflict.new_value;
                fix.count = conflict.count;
                fix.evidence_episodes = conflict.evidence_episodes;
                for other in &mut self.pending_conflicts {
                    if other.kind == "dong_am" && other.target_label == fix.wrong {
                        other.old_value = fix.right.clone();
                    }
                }
            }
            fix.locked = true;
        }
    }

    pub fn character_name(&self, id: &str) -> String {
        self.characters
            .iter()
            .find(|c| c.id == id)
            .map(|c| {
                if c.vi.trim().is_empty() {
                    c.zh.clone()
                } else {
                    c.vi.clone()
                }
            })
            .unwrap_or_else(|| id.to_string())
    }
}

/// Live guard mirroring T083/T097: detects when a lower-ranked speaker uses 'ta' or calls a superior 'ngươi'.
pub fn detect_hierarchy_inversion(rel: &ProjectRelationship) -> Option<String> {
    let check_lower = |terms: &AddressTerms, who: &str| -> Option<String> {
        let s = terms.self_vi.to_lowercase();
        let o = terms.other_vi.to_lowercase();
        if s.split('/').any(|p| p.trim() == "ta") || o.split('/').any(|p| p.trim() == "ngươi") {
            return Some(format!(
                "Cảnh báo đảo vai vế: {who} đang ở vai dưới nhưng dùng '{}' / '{}'.",
                terms.self_vi, terms.other_vi
            ));
        }
        None
    };
    match rel.hierarchy {
        Hierarchy::AAboveB => check_lower(&rel.b_to_a, "B"),
        Hierarchy::BAboveA => check_lower(&rel.a_to_b, "A"),
        Hierarchy::Equal => None,
    }
}

pub fn validate_project_id(id: &str) -> Result<()> {
    ensure!(
        !id.is_empty()
            && id
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'_'),
        "Mã Project không hợp lệ"
    );
    Ok(())
}

pub fn project_dir(work: &Path, project_id: &str) -> Result<PathBuf> {
    validate_project_id(project_id)?;
    Ok(work.join("projects").join(project_id))
}

pub(crate) fn sync_pending(dir: &Path) -> Result<bool> {
    let path = dir.join("project-sync.json");
    if !path.try_exists()? {
        return Ok(false);
    }
    #[derive(Deserialize)]
    struct SyncState {
        state: String,
    }
    let record: SyncState = serde_json::from_reader(File::open(path)?)?;
    match record.state.as_str() {
        "pending" => Ok(true),
        "synced" => Ok(false),
        _ => anyhow::bail!("Trạng thái đồng bộ không hợp lệ"),
    }
}

pub fn load_bible(work: &Path, project_id: &str) -> Result<ProjectBible> {
    let dir = project_dir(work, project_id)?;
    let path = dir.join("bible.json");
    let file = match File::open(&path) {
        Ok(file) => file,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => {
            return Ok(ProjectBible::empty(project_id));
        }
        Err(e) => return Err(e).with_context(|| format!("Không thể đọc {}", path.display())),
    };
    let mut bible: ProjectBible =
        serde_json::from_reader(file).context("Tệp bible.json của Project không hợp lệ")?;
    ensure!(
        bible.schema_version == 2 && bible.project_id == project_id,
        "Sai Project hoặc phiên bản Bible"
    );
    if bible.revision.is_empty() {
        bible.revision = "legacy".into();
    }
    Ok(bible)
}

pub fn save_bible(
    work: &Path,
    project_id: &str,
    bible: &ProjectBible,
    expected: &str,
) -> Result<()> {
    let dir = project_dir(work, project_id)?;
    fs::create_dir_all(dir.join("portraits"))?;
    fs::create_dir_all(dir.join("snapshots"))?;
    let path = dir.join("bible.json");
    let lock = File::options()
        .create(true)
        .truncate(false)
        .read(true)
        .write(true)
        .open(dir.join("bible.lock"))?;
    lock.lock()?;
    let current = load_bible(work, project_id)?;
    ensure!(
        bible.project_id == project_id
            && bible.schema_version == 2
            && !bible.revision.is_empty()
            && bible.revision != expected,
        "Sai Project hoặc phiên bản Bible"
    );
    if current.revision != expected {
        // Keep the rejected edits separately so reopening the project cannot discard them.
        let draft = dir.join("snapshots").join(format!(
            "unsaved-{}.json",
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)?
                .as_nanos()
        ));
        let mut file = File::create_new(&draft)?;
        serde_json::to_writer_pretty(&mut file, bible)?;
        file.sync_all()?;
        anyhow::bail!(
            "Project Bible đã thay đổi. Hãy mở lại Project. Bản sửa riêng ở {}",
            draft.display()
        );
    }
    if !expected.is_empty() {
        let previous = dir.join("snapshots/previous.json.tmp");
        fs::copy(&path, &previous)?;
        fs::rename(previous, dir.join("snapshots/previous.json"))?;
    }
    let tmp = dir.join("bible.json.tmp");
    let mut file = File::create(&tmp)?;
    serde_json::to_writer_pretty(&mut file, bible)?;
    file.write_all(b"\n")?;
    file.sync_all()?;
    drop(file);
    fs::rename(&tmp, &path).context("Không thể lưu bible.json của Project")?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn detects_hierarchy_inversion_on_subordinate() {
        let inverted = ProjectRelationship {
            id: "r1".into(),
            char_a_id: "boss".into(),
            char_b_id: "minion".into(),
            relation_type: "Chủ tớ".into(),
            hierarchy: Hierarchy::AAboveB,
            a_to_b: AddressTerms {
                self_vi: "bổn tọa".into(),
                other_vi: "ngươi".into(),
            },
            b_to_a: AddressTerms {
                self_vi: "ta".into(),
                other_vi: "ngươi".into(),
            },
            locked: false,
            evidence_episodes: vec![],
        };
        assert!(detect_hierarchy_inversion(&inverted).is_some());

        let valid = ProjectRelationship {
            b_to_a: AddressTerms {
                self_vi: "thuộc hạ".into(),
                other_vi: "chủ nhân".into(),
            },
            ..inverted
        };
        assert!(detect_hierarchy_inversion(&valid).is_none());
    }

    #[test]
    fn conflict_resolution_moves_only_selected_evidence() {
        let mut data = ProjectBible::empty("p");
        data.homophone_fixes.push(ProjectHomophoneFix {
            wrong: "A".into(),
            right: "B".into(),
            count: 1,
            evidence_episodes: vec!["1".into()],
            locked: true,
        });
        data.pending_conflicts.push(PendingConflict {
            kind: "dong_am".into(),
            target_label: "A".into(),
            new_value: "C".into(),
            count: 2,
            evidence_episodes: vec!["2".into(), "3".into()],
            ..Default::default()
        });
        let mut keep = data.clone();
        keep.resolve_conflict(0, true);
        assert_eq!(keep.homophone_fixes[0].right, "B");
        assert_eq!(keep.homophone_fixes[0].count, 1);
        data.resolve_conflict(0, false);
        let fix = &data.homophone_fixes[0];
        assert!(fix.locked && data.pending_conflicts.is_empty());
        assert_eq!(fix.right, "C");
        assert_eq!(fix.evidence_episodes, ["2", "3"]);
        assert_eq!(fix.count, 2);
    }

    #[test]
    fn stale_and_corrupt_bibles_are_not_overwritten() {
        let root = std::env::temp_dir().join(format!("pha-ngu-stale-{}", std::process::id()));
        let mut data = ProjectBible::empty("p");
        let expected = data.advance_revision();
        save_bible(&root, "p", &data, &expected).unwrap();
        let mut stale = data.clone();
        let expected = data.advance_revision();
        data.story_memory.rolling_summary = "approved".into();
        save_bible(&root, "p", &data, &expected).unwrap();
        let old = stale.advance_revision();
        assert!(save_bible(&root, "p", &stale, &old).is_err());
        assert_eq!(
            load_bible(&root, "p").unwrap().story_memory.rolling_summary,
            "approved"
        );
        let dir = project_dir(&root, "p").unwrap();
        assert!(dir.join("snapshots/previous.json").is_file());
        assert!(
            fs::read_dir(dir.join("snapshots"))
                .unwrap()
                .flatten()
                .any(|f| f.file_name().to_string_lossy().starts_with("unsaved-"))
        );
        for raw in ["{", "{}", r#"{"schema_version":2,"project_id":"p"}"#] {
            fs::write(dir.join("bible.json"), raw).unwrap();
            assert!(save_bible(&root, "p", &data, &expected).is_err());
            assert_eq!(fs::read_to_string(dir.join("bible.json")).unwrap(), raw);
        }
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    #[cfg(windows)]
    fn python_worker_and_rust_share_the_windows_lock_and_revision() {
        let python = Path::new(".venv/Scripts/python.exe");
        if !python.is_file() {
            return;
        }
        let root = std::env::temp_dir().join(format!("pha-ngu-interop-{}", std::process::id()));
        let mut data = ProjectBible::empty("p");
        let expected = data.advance_revision();
        save_bible(&root, "p", &data, &expected).unwrap();
        let dir = project_dir(&root, "p").unwrap();
        let lock = File::options()
            .read(true)
            .write(true)
            .open(dir.join("bible.lock"))
            .unwrap();
        lock.lock().unwrap();
        let worker = |code: &str| {
            std::process::Command::new(python)
                .args(["-B", "-X", "utf8", "-c", code])
                .arg(&dir)
                .output()
                .unwrap()
        };
        let result = worker(
            r#"
import sys, pathlib, msvcrt
with (pathlib.Path(sys.argv[1]) / 'bible.lock').open('r+b') as f:
    try: msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError: sys.exit(0)
    sys.exit(1)
"#,
        );
        assert!(result.status.success(), "{:?}", result);
        drop(lock);
        let result = worker(
            r#"
import sys
sys.path.insert(0,'backend')
import project_bible as p
d = sys.argv[1]
b = p.load(d,'p')
for ep, right in [('1','B'),('2','C'),('2','C')]:
    p.commit_episode(d,b,dict(homophone_fixes=[dict(wrong='A',right=right)]),episode_id=ep)
"#,
        );
        assert!(result.status.success(), "{:?}", result);
        let mut updated = load_bible(&root, "p").unwrap();
        assert_ne!(updated.revision, data.revision);
        updated.resolve_conflict(0, false);
        let previous = updated.advance_revision();
        save_bible(&root, "p", &updated, &previous).unwrap();
        let result = worker(
            r#"
import sys
sys.path.insert(0,'backend')
import project_bible as p
fix, = p.load(sys.argv[1],'p')['homophone_fixes']
assert fix['right']=='C' and fix['locked'] and fix['evidence_episodes']==['2'] and fix['count']==1
"#,
        );
        assert!(result.status.success(), "{:?}", result);
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn round_trips_project_bible_atomically() {
        let root = std::env::temp_dir().join(format!("pha-ngu-proj-{}", std::process::id()));
        let mut bible = ProjectBible::empty("proj-1");
        bible.characters.push(ProjectCharacter {
            id: "c1".into(),
            zh: "叶凡".into(),
            vi: "Diệp Phàm".into(),
            locked: true,
            ..Default::default()
        });
        let expected = bible.advance_revision();
        save_bible(&root, "proj-1", &bible, &expected).unwrap();
        let loaded = load_bible(&root, "proj-1").unwrap();
        assert_eq!(loaded.characters.len(), 1);
        assert_eq!(loaded.characters[0].vi, "Diệp Phàm");
        assert!(loaded.characters[0].locked);
        let _ = fs::remove_dir_all(&root);
    }
}
