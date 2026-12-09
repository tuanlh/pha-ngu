"""How much the export speeds each voice line up, from a TTS manifest (real audio_ms) or from the syllable count.

  python qa/speedup_report.py <voice/manifest.json | translation.json> [more files ...]

Uses the exporter's own rule (src/media.rs): a line's slot starts at its start (not before the previous slot ended)
and ends 650 ms after its end, never past the next line's start; tempo = voice seconds / slot seconds, at least 1.
Without audio_ms the voice length is estimated as 0.27 s + 0.20 s per syllable (VieNeu v3 Turbo, R2 0.93).
"""
import json
from pathlib import Path
import statistics
import sys

TAIL_MS = 650


def tempos(lines):
    result, last_end = [], 0
    for i, line in enumerate(lines):
        start = max(line["start_ms"], last_end)
        following = lines[i + 1]["start_ms"] if i + 1 < len(lines) else float("inf")
        end = max(min(line["end_ms"] + TAIL_MS, following), start)
        last_end = end
        slot = max((end - start) / 1000, 0.10)
        voice = line["audio_ms"] / 1000 if "audio_ms" in line else 0.27 + 0.20 * len(line["vi"].split())
        result.append(max(1.0, voice / slot))
    return result


def report(path):
    lines = json.loads(Path(path).read_text(encoding="utf-8"))
    values = tempos(lines)
    real = "audio_ms" in lines[0]
    count = len(values)
    share = lambda limit: 100 * sum(v > limit for v in values) / count  # noqa: E731
    syllables = [len(line["vi"].split()) for line in lines]
    print(f"{path}  ({'real audio' if real else 'estimated'}, {count} lines)")
    print(f"  tempo > 1.15: {share(1.15):4.1f}%   > 1.3: {share(1.3):4.1f}%   > 1.5: {share(1.5):4.1f}%   "
          f"> 2: {share(2):4.1f}%   max {max(values):.2f}   mean {statistics.mean(values):.3f}")
    print(f"  syllables per line: mean {statistics.mean(syllables):.2f}, total {sum(syllables)}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    for name in sys.argv[1:]:
        report(name)
