"""Scene batching, context windows and parallel translation scheduling."""

import os

from translate import SCENE_GAP_MS, mandarin


# Measured on one 30-minute clip (T066): 60-80 lines read best; from about 110 the model starts copying the
# prompt back (Chinese, tags) and quality drops. The hard ceiling is BATCH_MAX + 8.
BATCH_LINES = 80
BATCH_MIN = 48
BATCH_MAX = 96
HISTORY_STEP = 1500
# A film longer than twice this many seconds is translated in parts of this length (see plan_segments).
SEGMENT_SECONDS = 1800
PART_TAIL_LINES = 40  # lines of the part before that an even part (plan_even_parts) reads with a draft Vietnamese
GROUP_MAX_LINES = 800  # most lines of one block group (group_max_lines): about 40k tokens of history
# Two subtitle cards are one spoken sentence when they follow within this gap (and the first does not end it).
SPLIT_GAP_MS = 300
TERMINAL = "。！？!?…"
# A card ending on one of these cannot end a sentence: 的 / 把 / 因为 … needs what follows.
OPEN_ENDINGS = ("的", "地", "得", "和", "跟", "把", "被", "因为", "如果", "要是", "虽然", "但", "但是", "就", "才",
                "还", "也", "不", "没", "在", "给", "让", "对", "从", "向", "为了", "而", "与", "及", "或")
def continues(lines, index):
    """True when line `index` and the next one are one spoken sentence cut into two subtitle cards."""
    if index + 1 >= len(lines):
        return False
    line, following = lines[index], lines[index + 1]
    text = mandarin(line).strip()
    if not text or text[-1] in TERMINAL or following["start_ms"] - line["end_ms"] > SPLIT_GAP_MS:
        return False
    shared = set(line.get("subtitle_asr") or []) & set(following.get("subtitle_asr") or [])
    return bool(shared) or text.rstrip("，,、").endswith(OPEN_ENDINGS)


def history_mode():
    """Sequential translation with the whole earlier film in the prompt (the default; DUB_CLOUD_HISTORY=0 for the
    old 8-line context in parallel streams): one stream, and every request starts with the same growing
    'earlier lines' block, so the API's prefix cache reuses it."""
    return (os.environ.get("DUB_CLOUD_HISTORY") or "1").strip().lower() not in {"0", "false", "no"}


def history_step():
    """Lines per history block (DUB_CLOUD_HISTORY_STEP; 0 keeps the whole earlier film, however long)."""
    try:
        return max(0, int(os.environ.get("DUB_CLOUD_HISTORY_STEP") or HISTORY_STEP))
    except ValueError:
        return HISTORY_STEP


def history_from(start):
    """First line of the earlier-lines block of a batch that starts at `start`.

    The whole film up to 2 * HISTORY_STEP lines (every film of up to about three hours: nothing changes for
    them); after that the block starts at a multiple of the step, so it holds between one and two steps of lines,
    stays the same for a whole step of batches (the API's prefix cache keeps hitting) and the prompt, its cost and
    its drift stop growing with a six-hour film. Names, titles and who calls whom live in the bible, not the history."""
    step = history_step()
    return 0 if step == 0 or start < 2 * step else (start // step - 1) * step


def batch_size():
    """Target lines per batch: BATCH_LINES, or DUB_CLOUD_BATCH_LINES (QA: compare batch sizes)."""
    try:
        return max(10, min(2000, int(os.environ.get("DUB_CLOUD_BATCH_LINES") or BATCH_LINES)))
    except ValueError:
        return BATCH_LINES


def plan_batches(lines, size=None):
    """(start, end) batches: cut at a scene gap once a batch is long enough, never past the maximum
    (BATCH_MIN / BATCH_MAX for the default size, the same proportions for another size)."""
    size = size or batch_size()
    low, high = (BATCH_MIN, BATCH_MAX) if size == BATCH_LINES else (round(size * 0.6), round(size * 1.3))
    batches = []
    start = 0
    for index in range(1, len(lines) + 1):
        length = index - start
        if index == len(lines):
            batches.append((start, index))
            break
        gap = lines[index]["start_ms"] - lines[index - 1]["end_ms"]
        inside = continues(lines, index - 1)  # a cut here would split one spoken sentence
        if ((length >= low and gap > SCENE_GAP_MS) or (length >= size and gap > 1500)
                or (length >= high and not inside) or length >= high + 8):
            batches.append((start, index))
            start = index
    return batches


def segment_seconds():
    """Length of one translation part (DUB_CLOUD_SEGMENT_SECONDS; 0 translates the film as one sequence)."""
    try:
        return max(0, int(os.environ.get("DUB_CLOUD_SEGMENT_SECONDS") or SEGMENT_SECONDS))
    except ValueError:
        return SEGMENT_SECONDS


def plan_segments(lines, batches):
    """Parts of a film longer than an hour, as lists of whole batches (None for a shorter film).

    A part runs for about 30 minutes and ends at the first batch boundary past that (batches already end at scene
    gaps). A last part shorter than 30 minutes joins the part before it, so no part is a few minutes with no
    context: every part runs 30 to 60 minutes. Parts are translated side by side with the one film bible, each
    with its own history from its first line, instead of one stream whose history grows with the whole film."""
    length = segment_seconds()
    if not lines or not batches or length <= 0:
        return None
    if (lines[-1]["end_ms"] - lines[0]["start_ms"]) / 1000 <= 2 * length:
        return None

    def seconds_of(part):
        return (lines[part[-1][1] - 1]["end_ms"] - lines[part[0][0]]["start_ms"]) / 1000

    parts = [[]]
    for batch in batches:
        parts[-1].append(batch)
        if seconds_of(parts[-1]) >= length and batch is not batches[-1]:
            parts.append([])
    if len(parts) > 1 and seconds_of(parts[-1]) < length:
        parts[-2].extend(parts.pop())
    return parts


def main_reasoning():
    """Thinking effort of the first translation of a block (DUB_CLOUD_MAIN_REASONING = none, low, medium or high);
    None keeps the configured effort. Review and repair requests always use the configured effort."""
    value = (os.environ.get("DUB_CLOUD_MAIN_REASONING") or "").strip().lower()
    return value if value in ("none", "low", "medium", "high") else None


def main_budget():
    """Experimental: DUB_CLOUD_MAIN_BUDGET=0 leaves the [≤N] reading budget (rule and row tags) out of the first
    translation of a block. Review and repair requests keep it, and so does the deterministic 'too long' check."""
    return (os.environ.get("DUB_CLOUD_MAIN_BUDGET") or "1").strip().lower() not in {"0", "false", "no", "off"}


def split_on_cut():
    """On unless DUB_CLOUD_SPLIT_CUT is 0/false/no/off. When a request uses its whole token budget thinking and returns
    no line at all, ask for each half of the block separately (the second half reading the first) instead of asking the
    identical thing again. A block of under 2 * SPLIT_MIN lines is still asked again as before."""
    return (os.environ.get("DUB_CLOUD_SPLIT_CUT") or "1").strip().lower() not in {"0", "false", "no", "off"}


def part_minutes():
    """Experimental (DUB_CLOUD_PART_MINUTES, 0 = off): translate any film of more than twice this many minutes in
    parts of about this length, side by side, instead of one sequential stream (see plan_even_parts)."""
    try:
        return max(0, int(os.environ.get("DUB_CLOUD_PART_MINUTES") or 0))
    except ValueError:
        return 0


def part_tail_lines():
    """Lines of the part before that a part reads with their Vietnamese (DUB_CLOUD_PART_TAIL; 0 = Chinese only)."""
    try:
        return max(0, int(os.environ.get("DUB_CLOUD_PART_TAIL") or PART_TAIL_LINES))
    except ValueError:
        return PART_TAIL_LINES


def plan_even_parts(lines, batches, minutes):
    """Parts of about `minutes` each, as lists of whole batches (None when the film is not longer than two parts).

    The film is cut into round(length / minutes) parts of equal length; each cut falls on the first batch boundary
    past its share, and batches already end at scene gaps, so a cut is a silence between scenes."""
    if not lines or not batches or minutes <= 0:
        return None
    total = (lines[-1]["end_ms"] - lines[0]["start_ms"]) / 1000
    count = round(total / (minutes * 60))
    if count < 2:
        return None
    parts = [[]]
    for batch in batches:
        parts[-1].append(batch)
        elapsed = (lines[batch[1] - 1]["end_ms"] - lines[0]["start_ms"]) / 1000
        if elapsed >= total * len(parts) / count and len(parts) < count and batch is not batches[-1]:
            parts.append([])
    return parts


def part_groups(blocks=0, lines=0):
    """How many groups of whole blocks a film is translated in, side by side (see plan_block_groups).

    DUB_CLOUD_PART_GROUPS = N forces N groups, 0 turns the groups off; unset, a film of `blocks` blocks gets
    round(blocks / 3) groups, at least 2 and at most 6 (measured 2026-12-12: 2 groups are 1.1-1.8x faster than one stream,
    3 a little more, 4 no more). Whatever the count, a group never holds more than group_max_lines() lines, so
    the history each request carries stays a few ten thousand tokens however long the film is (T085)."""
    value = os.environ.get("DUB_CLOUD_PART_GROUPS")
    if value is None or not value.strip():
        count = max(2, min(6, int(blocks / 3 + 0.5))) if blocks else 0
    else:
        try:
            count = max(0, int(value))
        except ValueError:
            return 0
    cap = group_max_lines()
    if count and cap and lines:
        count = max(count, -(-lines // cap))
    return count


def group_max_lines():
    """Most lines in one block group (DUB_CLOUD_GROUP_MAX_LINES, 0 = no cap): about 46 prompt tokens per line, so 800
    lines are about 40k tokens of history, far below a long-context model's limit and the point where history
    stops helping."""
    try:
        return max(0, int(os.environ.get("DUB_CLOUD_GROUP_MAX_LINES") or GROUP_MAX_LINES))
    except ValueError:
        return GROUP_MAX_LINES


def plan_block_groups(batches, count):
    """`count` contiguous groups of whole blocks with as equal a number of lines as the block sizes allow.

    With blocks of about the same size that is the same number of blocks in each group (7 blocks in 3 groups: 2, 2, 3 in some order;
    9 blocks: 3, 3, 3), so no group is much longer than the others and the film takes as long as one group. Every group
    keeps at least two blocks, else its history would not be worth the part's extra requests (None when there are not
    two such groups)."""
    count = min(count, len(batches) // 2)
    if count < 2:
        return None
    sizes = [b[1] - b[0] for b in batches]
    total = len(batches)
    prefix = [0]
    for size in sizes:
        prefix.append(prefix[-1] + size)
    inf = float("inf")
    # best[k][i]: the smallest possible longest group when the first i blocks form k groups of two or more blocks.
    best = [[inf] * (total + 1) for _ in range(count + 1)]
    cut = [[0] * (total + 1) for _ in range(count + 1)]
    best[0][0] = 0
    for k in range(1, count + 1):
        for i in range(2 * k, total + 1):
            for j in range(2 * (k - 1), i - 1):
                longest = max(best[k - 1][j], prefix[i] - prefix[j])
                if longest < best[k][i]:
                    best[k][i], cut[k][i] = longest, j
    if best[count][total] == inf:
        return None
    groups, i = [], total
    for k in range(count, 0, -1):
        j = cut[k][i]
        groups.append(batches[j:i])
        i = j
    return groups[::-1]


def long_segments():
    """Off by default: DUB_CLOUD_LONG_SEGMENTS=1 translates a film longer than an hour in 30-minute segments (plan_segments,
    the default until 2026-12-13) instead of block groups."""
    return (os.environ.get("DUB_CLOUD_LONG_SEGMENTS") or "0").strip().lower() in {"1", "true", "yes", "on"}


def plan_parallel_parts(lines, batches, concurrent=None):
    """(parts, drafted): the parts a film is translated in side by side, or (None, False) for one sequential stream.

    `drafted` is True for parts that read a draft Vietnamese of the lines before them (even parts, block groups);
    the 30-minute segments of a long film read those lines in Chinese only. Block groups never outnumber `concurrent`
    (the requests the client may have in flight): more groups than that would wait for each other.
    A film of any length is cut into block groups (T085, E6: 2x faster than 30-minute segments for a 146-minute film,
    41k instead of 70k tokens at most per request, not worse in a blind reading; Tuan 2026-12-13);
    DUB_CLOUD_LONG_SEGMENTS=1 brings back the 30-minute segments of a film longer than an hour."""
    if not history_mode():
        return None, False
    if part_minutes() > 0:
        parts = plan_even_parts(lines, batches, part_minutes())
        if parts and len(parts) > 1:
            return parts, True
    if long_segments():
        parts = plan_segments(lines, batches)
        if parts and len(parts) > 1:
            return parts, False
    count = part_groups(len(batches), len(lines))
    if concurrent is not None:
        count = min(count, concurrent)
        # The line cap wins over the request limit: a group of 1 250 lines (3 requests allowed) would carry 60k tokens
        # of history. Groups beyond the limit wait for a free request slot instead (E6, 2026-12-12).
        cap = group_max_lines()
        if count > 1 and cap:
            count = max(count, -(-len(lines) // cap))
    if count > 1:
        parts = plan_block_groups(batches, count)
        if parts and len(parts) > 1:
            return parts, True
    return None, False


def plan_streams(batches, count):
    """Split the batch list into at most `count` contiguous runs of similar line counts."""
    if not batches:
        return []
    total = batches[-1][1] - batches[0][0]
    streams = [[]]
    target = total / max(1, count)
    done = 0
    for batch in batches:
        if streams[-1] and done >= target * len(streams) and len(streams) < count:
            streams.append([])
        streams[-1].append(batch)
        done += batch[1] - batch[0]
    return streams
