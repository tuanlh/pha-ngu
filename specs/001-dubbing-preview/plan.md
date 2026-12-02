# Implementation Plan — Thuyết minh mẫu phim Trung

## Summary

Rust Windows desktop application, fixed 180-second preview cap, resumable local per-stage orchestration. Isolate native model runtimes behind a CLI.

## Technical Context

Windows x64 MSVC stable, eframe/egui with native file picker, serde JSON, FFmpeg CUDA/NVENC, Python CUDA model runners and llama.cpp CUDA. The Rust CLI provides stage/recovery test entry points. Model runs are serial. Film content is local.

## Constitution Check

The input gate exists in preview stage and downstream bounds are validated. Clear stage APIs and CUDA evidence are mandatory. UI work and runtime work proceed in parallel behind fixed interfaces. An independent agent reports against every task before it is checked off.

## Project Structure

- `src/` desktop, job engine, media, child processes, health/watchdog and QA CLI.
- `backend/` per-model worker modules and setup.
- `specs/001-dubbing-preview/` requirements, research, contracts, tests and evidence.
- `.codex/` project roles for foreground implementation and read-only verification.

## Design

1. Rust creates a per-job work directory and copies input metadata into a durable job. FFmpeg cuts and NVENC-encodes at most 180 s. Audio for ASR is extracted from that preview.
2. BS-RoFormer separates the stereo source on CUDA before ASR. Python stages exchange timestamped JSON and per-line WAVs. Child stdout conveys progress. FFmpeg telemetry and model logs persist per stage.
3. Rust reads WAVs and schedules narration by timestamps. Tempo fitting avoids flooding the next line. The isolated stereo soundtrack is lowered during spoken audio. Export reuses the video stream, validates duration and decodes all frames with CUDA before publication.
4. The Rust worker atomically persists per-stage and 120-second snapshots. Pause stops active child workload. Resume retains validated stages and reruns any unfinished unit that was not journaled. UI responsiveness and pipeline liveness have separate checks.
5. Vietnamese UI uses slate, cream and amber. Three pages share a linear step header. Initial screen is a single file action, processing has the stage and health status, and the final screen offers opening the file and folder. The GUI thread only renders and handles UI events.
6. QA checks hardware telemetry, pause/restart, checkpoints and intentional failure, end-to-end media and human-readable quality evidence at beginning/middle/end.
