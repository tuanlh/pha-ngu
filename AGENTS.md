# Phá Ngữ

Read [.specify/memory/constitution.md](.specify/memory/constitution.md) and [the feature tasks](specs/001-dubbing-preview/tasks.md). Use the Spec Kit Codex integration. Record verification evidence in the feature QA report before checking off a task. Serialize GPU-heavy smoke runs on the one physical GPU. The GUI runs the whole selected file when the user clicks the start button. Use the pre-cut sample for real-media QA. Run the original full film only on the user's explicit request. When fixing OCR, ASR, or translation bugs, always use general, film-agnostic solutions that work across all videos (never hardcode film-specific names, lines, or one-off patches); after every new fix, add regression unit tests and re-verify previously fixed cases across prior tested videos to prevent regressions.

Never delete job data in `work/`: automatic cleanup of finished jobs is hard-locked off (`cleanup::LOCKED` in `src/cleanup.rs`, task T075) and only the owner may re-enable it. Before running the app or `qa` against existing `work/` folders, read what start-up does to them.

Whenever a change alters what the GUI looks like (colours, wording, layout, a new or removed page, dialog or button), re-capture the screenshots in `docs/images/` with `qa/screenshots.ps1` (see `docs/phat-trien.md`), check them by eye, update `README.md` if a page was added or renamed, and commit the new images together with the UI change. The README is the first thing end users see; stale screenshots mislead them.

## Specs first, decisions recorded, rules respected

Rules from the project owner (Tuan). They apply to every agent and thread, in addition to the rules above.

1. **Read `specs/001-dubbing-preview/` before you change anything**: `spec.md`, `plan.md`, `tasks.md`, and the "Sổ quyết định" table in `research.md`, which indexes every decision and every rejected option (so do not re-propose or re-test a rejected direction without saying why the old result no longer holds). Then read the topic file you touch (`translate-loop.md`, `mix.md`, `tts-voice.md`, `de-xuat-*.md`, `qa.md`).
2. **Record every decision and experiment in the spec, in the same change**: what was done, why, the measured numbers, and the options that were rejected. Put it in `research.md` (and `plan.md` when the design changes, `tasks.md` for the task, `qa.md` for the evidence). Do not create a new decision file or leave it only in chat, a memory note or a commit message. Say plainly which numbers were not re-measured.
3. **Follow every project rule** (this file, the constitution, the spec). If a task seems to need something different from a rule, stop and ask Tuan first, with an explanation of why, the concrete pros and cons, and the trade-off against the rule. Do not decide it yourself, and do not work around a rule another way.
4. **When you run a video and review its output for errors, fix the app first** (prompt, Film Bible, automatic checks, code) so later videos come out right. Patching only the output files needs Tuan's OK first.
5. **Never delete job or intermediate files** unless Tuan asks for it (see the `work/` rule above). Ask before pushing to `main`.
