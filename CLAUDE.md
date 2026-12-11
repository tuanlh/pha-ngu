# Phá Ngữ

@AGENTS.md

## Spec Kit (Claude Code)

Spec Kit is integrated for both Codex (`.agents/skills/`) and Claude Code (`.claude/skills/`).
In Claude Code use the slash commands: `/speckit-constitution`, `/speckit-specify`, `/speckit-clarify`,
`/speckit-plan`, `/speckit-tasks`, `/speckit-analyze`, `/speckit-checklist`, `/speckit-implement`, `/speckit-converge`.
Where AGENTS.md says "Spec Kit Codex integration", Claude Code uses these skills instead; the shared
constitution, templates and scripts live in `.specify/`.

## Rules for every Claude thread

Read `specs/001-dubbing-preview/` first (start with the "Sổ quyết định" table in `research.md`), record every decision and experiment there in the same change, and ask Tuan before deviating from any project rule, explaining why and giving the pros, cons and trade-offs. The full text is in AGENTS.md, section "Specs first, decisions recorded, rules respected".
