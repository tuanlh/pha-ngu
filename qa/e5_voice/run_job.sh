#!/bin/bash
# usage: run_job.sh <job id> <name> <ids|none>   (from the repo root); translates into runs/<name>, the job is untouched
set -e
ROOT=/c/Users/ad/Code/thuyetminh-video-trung-quoc
SHORT=${1##*-}
JOB=$ROOT/work/$1
RUN=$ROOT/work/e5-diarization/runs/$2
mkdir -p "$RUN/series"
cp -n "$ROOT"/work/series/* "$RUN/series/" 2>/dev/null || true
cp -n "$JOB/translation.json.cloud-bible.json" "$RUN/" 2>/dev/null || true
export DUB_WORK_DIR="$(cygpath -w "$ROOT/work")"
export DUB_SERIES_DIR="$(cygpath -w "$RUN/series")"
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1  # before the title: the file name is Vietnamese
# Assigned on its own line so that a failure stops the script; the app always passes the file name as the title.
TITLE="$("$ROOT/.venv/Scripts/python.exe" -c "import json,sys,ntpath; print(ntpath.splitext(ntpath.basename(json.load(open(sys.argv[1],encoding='utf-8'))['source']))[0])" "$JOB/job.json" | tr -d '\r')"
[ -n "$TITLE" ] || { echo "no title from $JOB/job.json"; exit 1; }
export DUB_SERIES_TITLE="$TITLE"  # DUB_SOURCE_TITLE only when the job uses the file name as a hint (this one does not)
export DUB_SUBTITLE_EVIDENCE="$(cygpath -w "$JOB/subtitles.json")"
export DUB_TRANSLATION_PROFILE=auto
unset DUB_CLOUD_VOICE_HINTS DUB_CLOUD_VOICE_IDS
if [ "$3" != none ]; then export DUB_CLOUD_VOICE_IDS="$(cygpath -w "$ROOT/work/e5-diarization/voice_ids/$SHORT.npz")"; fi
echo "start $(date -Iseconds) voice=$3 title=$DUB_SERIES_TITLE"
"$ROOT/.venv/Scripts/python.exe" -u "$ROOT/backend/worker.py" translate --input "$(cygpath -w "$JOB/asr.json")" --output "$(cygpath -w "$RUN/translation.json")"
echo "end $(date -Iseconds) exit $?"
