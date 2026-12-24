//! Retry a job that failed by itself, never one the user stopped.
//!
//! A cloud hiccup (`HTTP 400`, a batch the model left out, a dropped connection) fails a job even though its
//! checkpoint is fine and a plain resume finishes it. The app resumes such a job again, a few times, with a pause
//! between tries. It never resumes a job the user paused or closed the window on, never one that is not `Failed`,
//! and never one whose message says a retry cannot help (a rejected key, files that were removed).

use std::{collections::HashMap, time::Duration};

use crate::{Job, Stage, Status};

/// Tries per job and step. The next step is counted on its own; only a start by hand resets a count.
pub const MAX_ATTEMPTS: u32 = 3;
const DELAYS: [Duration; MAX_ATTEMPTS as usize] = [
    Duration::from_secs(30),
    Duration::from_secs(120),
    Duration::from_secs(300),
];

/// Failures where trying again only repeats the same error.
const PERMANENT: [&str; 13] = [
    "api từ chối khóa",
    "không tìm thấy endpoint",
    "đã bị dọn",
    "hãy thuyết minh lại",
    "không hợp lệ",
    "đã thay đổi",
    "chưa cấu hình dịch cloud",
    "http 402",
    "insufficient_quota",
    "token_package_exhausted",
    "hết hạn mức",
    "insufficient balance",
    "quota",
];

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Decision {
    /// Resume after `after`; this is try `attempt` of `MAX_ATTEMPTS`.
    Retry { after: Duration, attempt: u32 },
    /// Leave the job for the user, with the reason (shown in plain words).
    Leave(Reason),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Reason {
    NotFailed,
    StoppedByUser,
    CannotBeFixedByRetrying,
    OutOfAttempts,
}

#[derive(Debug, Default)]
pub struct AutoResume {
    /// Jobs the user paused or closed on; cleared when the user starts the job again.
    stopped_by_user: Vec<String>,
    /// Automatic tries so far, keyed by job and step.
    attempts: HashMap<(String, usize), u32>,
}

impl AutoResume {
    /// The user asked to pause, or closed the window while the job ran.
    pub fn user_stopped(&mut self, id: &str) {
        if !self.stopped_by_user.iter().any(|item| item == id) {
            self.stopped_by_user.push(id.to_owned());
        }
    }

    /// The user started or resumed the job by hand: it is theirs again, with a fresh count.
    pub fn user_started(&mut self, id: &str) {
        self.stopped_by_user.retain(|item| item != id);
        self.attempts.retain(|(job, _), _| job != id);
    }

    /// A job ended in `job.status`. Decide whether to resume it, and count the try when so.
    pub fn failed(&mut self, job: &Job) -> Decision {
        if job.status != Status::Failed {
            return Decision::Leave(Reason::NotFailed);
        }
        if self.stopped_by_user.iter().any(|item| item == &job.id) {
            return Decision::Leave(Reason::StoppedByUser);
        }
        let lower = job.message.to_lowercase();
        if crate::AgyState::from_failure(&job.message).is_some()
            || PERMANENT.iter().any(|text| lower.contains(text))
        {
            return Decision::Leave(Reason::CannotBeFixedByRetrying);
        }
        let tries = self
            .attempts
            .entry((job.id.clone(), step(job.stage)))
            .or_insert(0);
        if *tries >= MAX_ATTEMPTS {
            return Decision::Leave(Reason::OutOfAttempts);
        }
        *tries += 1;
        Decision::Retry {
            after: DELAYS[(*tries - 1) as usize],
            attempt: *tries,
        }
    }

    /// Whether a retry that waits for its time may still go ahead: the user can pause or stop it meanwhile.
    pub fn may_run(&self, id: &str) -> bool {
        !self.stopped_by_user.iter().any(|item| item == id)
    }
}

fn step(stage: Stage) -> usize {
    stage.index()
}

pub fn explain(reason: Reason) -> &'static str {
    match reason {
        Reason::NotFailed => "",
        Reason::StoppedByUser => "Bạn đã dừng công việc này nên ứng dụng không tự chạy lại.",
        Reason::CannotBeFixedByRetrying => "Lỗi này không tự hết khi thử lại, cần bạn xử lý.",
        Reason::OutOfAttempts => "Đã tự thử lại 3 lần mà vẫn lỗi, cần bạn xem lại.",
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn job(id: &str, stage: Stage, status: Status, message: &str) -> Job {
        let mut job: Job = serde_json::from_value(serde_json::json!({
            "id": id, "source": "phim.mp4", "output": "phim_thuyetminh.mp4", "status": "Ready",
            "stage": "Preview", "progress": 0.0, "message": "", "checkpoint_at": 1,
            "source_length": 1, "source_modified": 1
        }))
        .unwrap();
        job.stage = stage;
        job.status = status;
        job.message = message.into();
        job
    }

    #[test]
    fn agy_account_failure_waits_for_user_recovery() {
        let mut auto = AutoResume::default();
        for state in [
            crate::AgyState::LoginRequired,
            crate::AgyState::SessionExpired,
        ] {
            let failed = job(
                "agy-job",
                Stage::Translate,
                Status::Failed,
                &format!("[agy:{}]", state.code()),
            );
            assert_eq!(
                auto.failed(&failed),
                Decision::Leave(Reason::CannotBeFixedByRetrying)
            );
        }
    }

    #[test]
    fn a_failed_job_is_retried_with_growing_pauses_then_left_alone() {
        let mut auto = AutoResume::default();
        let failed = job(
            "1",
            Stage::Translate,
            Status::Failed,
            "HTTP 400: Bad Request",
        );
        let mut pauses = Vec::new();
        for expected in 1..=MAX_ATTEMPTS {
            match auto.failed(&failed) {
                Decision::Retry { after, attempt } => {
                    assert_eq!(attempt, expected);
                    pauses.push(after);
                }
                other => panic!("expected a retry, got {other:?}"),
            }
        }
        assert!(pauses.windows(2).all(|pair| pair[0] < pair[1]));
        assert_eq!(auto.failed(&failed), Decision::Leave(Reason::OutOfAttempts));
    }

    #[test]
    fn a_job_the_user_paused_or_closed_is_never_resumed() {
        let mut auto = AutoResume::default();
        auto.user_stopped("1");
        // The failure that follows a user stop (the worker was told to stop and gave an error) is theirs.
        let failed = job(
            "1",
            Stage::Voice,
            Status::Failed,
            "Tiến trình trả về exit code: 1",
        );
        assert_eq!(auto.failed(&failed), Decision::Leave(Reason::StoppedByUser));
        assert!(!auto.may_run("1"));
    }

    #[test]
    fn a_paused_or_finished_job_is_not_touched() {
        let mut auto = AutoResume::default();
        for status in [
            Status::Paused,
            Status::Complete,
            Status::Ready,
            Status::Running,
        ] {
            let other = job("1", Stage::Voice, status, "");
            assert_eq!(auto.failed(&other), Decision::Leave(Reason::NotFailed));
        }
    }

    #[test]
    fn the_stop_is_forgotten_only_when_the_user_starts_the_job_again() {
        let mut auto = AutoResume::default();
        auto.user_stopped("1");
        auto.user_stopped("1");
        auto.user_started("1");
        assert!(auto.may_run("1"));
        let failed = job("1", Stage::Voice, Status::Failed, "lỗi bất kỳ");
        assert!(matches!(
            auto.failed(&failed),
            Decision::Retry { attempt: 1, .. }
        ));
    }

    #[test]
    fn stopping_one_job_does_not_stop_the_retries_of_another() {
        let mut auto = AutoResume::default();
        auto.user_stopped("1");
        let other = job("2", Stage::Translate, Status::Failed, "HTTP 400");
        assert!(matches!(auto.failed(&other), Decision::Retry { .. }));
        assert!(auto.may_run("2"));
    }

    #[test]
    fn errors_a_retry_cannot_fix_are_left_to_the_user() {
        let mut auto = AutoResume::default();
        for message in [
            "API từ chối khóa truy cập (401).",
            "Công việc không còn translation.json (đã bị dọn hoặc xóa). Hãy thuyết minh lại video",
            "Video nguồn đã thay đổi",
            "Chưa cấu hình dịch cloud. Mở File → Cài đặt để nhập Base URL, API key và model.",
            "HTTP 402: TOKEN_PACKAGE_EXHAUSTED",
            "Yêu cầu dịch cloud bị từ chối: HTTP 402: insufficient balance / quota exceeded",
        ] {
            let failed = job("1", Stage::Translate, Status::Failed, message);
            assert_eq!(
                auto.failed(&failed),
                Decision::Leave(Reason::CannotBeFixedByRetrying),
                "{message}"
            );
        }
    }

    #[test]
    fn each_step_has_its_own_count_and_a_manual_start_resets_it() {
        let mut auto = AutoResume::default();
        let translate = job("1", Stage::Translate, Status::Failed, "HTTP 400");
        for _ in 0..MAX_ATTEMPTS {
            assert!(matches!(auto.failed(&translate), Decision::Retry { .. }));
        }
        assert_eq!(
            auto.failed(&translate),
            Decision::Leave(Reason::OutOfAttempts)
        );
        let voice = job("1", Stage::Voice, Status::Failed, "GPU");
        assert!(matches!(
            auto.failed(&voice),
            Decision::Retry { attempt: 1, .. }
        ));
        auto.user_started("1");
        assert!(matches!(
            auto.failed(&translate),
            Decision::Retry { attempt: 1, .. }
        ));
    }
}
