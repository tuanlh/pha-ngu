"""Translate each video with AGY grid4 or reviewed Chat batches."""

from collections import ChainMap
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import sys
import threading
import time

import agy_timing as timing
import zipfile

from cloud import Client, CloudError
from agy_client import TURN_RULES
from cloud_batch_plan import (
    BATCH_LINES, BATCH_MAX, PART_TAIL_LINES, SPLIT_GAP_MS, TERMINAL, batch_size, continues, group_max_lines, history_from, history_mode,
    history_step, long_segments, main_budget, main_reasoning, part_groups, part_minutes, part_tail_lines,
    plan_batches, plan_block_groups, plan_even_parts, plan_parallel_parts, plan_segments, plan_streams,
    segment_seconds, split_on_cut,
)
from cloud_checkpoint import _hash, _source_key, restore_batches, save_batch
from cloud_dialogue_checks import (FUTURE_RANK_NOTE, IMPOSSIBILITY_NOTE, IMPOSTOR_NOTE, condition_missing, conditional_plan_labels, contextual_question_missing,
                                   deferential_departure, direct_address, finish_line,
                                   future_rank_inversion, guard_unclear_dialogue, group_problems,
                                   keep_deferential_departure, line_problems, meaning_problems,
                                   respectful_hail, restore_split_meaning, seconds, self_words)
from common import progress as _progress, read_json, write_json
from profiles import PROFILE_IDS, compose_name, load_profile, resolve_profile_id
import vision_speakers
from subtitle_evidence import apply_evidence, load_evidence
from translate import (
    GENERIC_ADDRESS, HAN, SCENE_GAP_MS, _name_forms, _place_forms, mandarin, normalize_dialogue, numeric_line,
    quantity_note,
)
from vision_speakers import announced_arrival

PROMPT_VERSION = "cloud-dialogue-v49"
CONTEXT_BEFORE = 8
SEGMENT_TAIL = 40  # source-only lines of the part before, shown at the start of a part so a scene is not cut blind
CONTEXT_AFTER = 4
VISION_BACKTRACK = 6
REASSURANCE_LOOKBACK = 3
REPAIR_ROUNDS = 2
CONTEXT_QUESTION_NOTE = ("this is a feasibility question after a hypothetical condition, and the other speaker "
                         "responds by advising against trying it; keep it as a yes/no question with '?'")
LESSONS_SHOWN = 40
BUDGET_TAG_RE = re.compile(r"\[≤\d+\]")


PLAIN_STREAMS = 3  # without history the batches run in at most this many independent streams, however many requests the key allows


SPLIT_MIN = 12  # a block (or review) answer that was cut off is split in two once it holds at least twice this many lines
# Reading budget (on by default, DUB_CLOUD_BUDGET=0 turns it off): VieNeu reads a line in about 0.27 s + 0.20 s per syllable (fitted on
# 2,795 real lines, R2 0.93) and the export speeds the voice up to fit the slot between the card's start and the next card.
TTS_BASE_SECONDS = 0.27
TTS_SECONDS_PER_SYLLABLE = 0.20
SLOT_TAIL_MS = 650
SPEEDUP_TARGET = 1.15
# A label the model meant for the speaker>listener column: Chinese names or roles, ? and brackets only.
LABEL = r"[\u3400-\u9fff?？()（）·]{1,12}"
LABEL_RE = re.compile(rf"^\s*({LABEL})\s*[>＞]\s*({LABEL})\s*[:：]?\s*(?=\S)")
ONLY_LABEL_RE = re.compile(rf"^\s*{LABEL}\s*[>＞]\s*{LABEL}\s*$")
# A deferential "other" term: the speaker who uses it does not call himself 'ta'.
DEFERENTIAL_OTHER = ("chủ nhân", "lão gia", "thiếu gia", "tiểu thư", "bệ hạ", "điện hạ", "nương nương", "sư phụ",
                     "sư tôn", "tiền bối", "công tử", "phu nhân", "lão phu nhân", "thiếu chủ", "vương gia", "đông gia", "đại nhân",
                     "ân công", "ông chủ")
# The voice tag of the prompt row ([M], [F], [?]) that the model sometimes copies into the speaker label.
VOICE_TAG_RE = re.compile(r"[\[［][MF?？][\]］]")
# The [voice X] tag (DUB_CLOUD_VOICE_IDS) copied into an answer, in whatever brackets and case; and the bare words
# of it used as a speaker's name, which name nobody.
VOICE_ID_TAG_RE = re.compile(r"[\[(（［【]\s*voice\s+[A-Z]\d*\s*[\])）］】](?:\s*[:：])?", re.I)
VOICE_ID_NAME_RE = re.compile(r"\bvoice\s+[A-Z]\d*\b", re.I)
SAY_LOCK = threading.Lock()


def progress(value, message):
    with SAY_LOCK:
        _progress(value, message)


@contextmanager
def waiting(value, message, every=20):
    """Keep the app's progress heartbeat alive while one long request is outstanding."""
    stop = threading.Event()

    def tick():
        started = time.monotonic()
        while not stop.wait(every):
            progress(value, f"{message} ({int(time.monotonic() - started)} giây)")

    thread = threading.Thread(target=tick, daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()


# ---------------------------------------------------------------------------------------------
# Source rendering


def _plain(text):
    return re.sub(r"[\W_]", "", text or "")


def heard(line):
    """What the speech recogniser heard, when it differs from the subtitle text."""
    asr = "".join(line.get("subtitle_asr") or []).strip()
    return asr if asr and _plain(asr) != _plain(mandarin(line)) else ""


def voice(line):
    return {"female": "F", "male": "M"}.get(line.get("gender"), "?")


def groups(lines, start, end):
    """Sentence groups [i, j) inside lines[start:end]: runs of cards joined by `continues`."""
    result, first = [], start
    for i in range(start, end):
        if i == end - 1 or not continues(lines, i):
            result.append((first, i + 1))
            first = i + 1
    return result


def budget_enabled():
    """On by default; DUB_CLOUD_BUDGET=0 turns the reading budget off."""
    return os.environ.get("DUB_CLOUD_BUDGET") != "0"


def reading_slots(lines, end_ms=None):
    """Seconds each card's voice may take in the export: from its start (not before the previous voice ended) to its
    end plus a short tail, never past the next card's start (the same rule as the exporter's `fit` step)."""
    slots, last_end = [], 0
    for i, line in enumerate(lines):
        start = max(line["start_ms"], last_end)
        following = lines[i + 1]["start_ms"] if i + 1 < len(lines) else float("inf")
        end = max(min(line["end_ms"] + SLOT_TAIL_MS, following,
                      end_ms if end_ms is not None else float("inf")), start)
        slots.append(max(0.1, (end - start) / 1000))
        last_end = end
    return slots


def syllable_budget(slot):
    """Most Vietnamese syllables that still fit `slot` seconds at the target speed-up."""
    return max(2, int((slot * SPEEDUP_TARGET - TTS_BASE_SECONDS) / TTS_SECONDS_PER_SYLLABLE))


def source_row(index, line, joined=False, voices=None):
    hint = f"  (ASR heard: {heard(line)})" if heard(line) else ""
    who = f"[voice {voices[index]}]" if voices and index in voices else ""
    mark = " ↪" if joined else ""
    limit = f"[≤{line['budget']}]" if line.get("budget") else ""
    confirmed = line.get("confirmed_dialogue") or {}
    if confirmed.get("speaker"):
        seen = f"[confirmed {confirmed['speaker']}>{confirmed['listener']}"
        if confirmed.get("self_vi"):
            seen += f"; self '{confirmed['self_vi']}', address '{confirmed['other_vi']}'"
        seen += "]"
    else:
        seen = f"[seen {line['seen']}]" if line.get("seen") else ""  # T093: who the video frames suggest speaks
    return f"{index + 1}|{seen}{who}[{voice(line)}][{seconds(line):.1f}s]{limit} {mandarin(line)}{mark}{hint}"


# ---------------------------------------------------------------------------------------------
# Batches


DIALOGUE_SYSTEM = """You translate Chinese film dialogue into Vietnamese for a voice-over narration track (a male narrator reads [M] lines, a female narrator reads [F] lines).
{genre}
Rules:
- Keep the exact meaning, tone and sentence type (question, exclamation, command) and every negation, number and name. Never turn a statement that something has not happened before (没…过, 从未, 未曾) into a rule or prohibition. Keep the stated subject and place, even for a very short subtitle. Preserve ambush/interception in 劫杀/截杀/伏杀. Check whether the scene establishes a death before saying that an attack killed its target.
- OCR often omits punctuation and ASR may insert a period after a question. If a buyer or patient proposes an extreme condition and the other person responds by explaining whether the offer or treatment works, keep the first speaker's yes/no question. A greeting followed by an answer about everyone's welfare is also a question. Follow turns across cards before assigning first-person references, including when a speaker concedes a price and the other speaker takes over.
- Natural, idiomatic spoken Vietnamese, concise enough to be read in the seconds shown for the line (about 5 syllables per second).
- Translate idioms, chengyu, proverbs, slang and set phrases by their meaning, as a Vietnamese speaker would say it; never word by word, and never a Sino-Vietnamese reading of an everyday word whose Vietnamese sense differs (方便 is convenient, not 'phương tiện'; 紧张 is nervous, not 'khẩn trương').
- When someone gives their name and then tells the listener what people call them, preserve the nickname in the second line. For a newly defined object, compare what it is made from, how it is made and what it is used for before treating OCR variants as separate terms. Keep distinct names if the dialogue distinguishes the objects.
- Exactly one Vietnamese line per numbered input line, never empty, never merged with another line.{budget}
- Preserve certainty about what cannot happen. For example, 不可能 and 绝无胜算 state impossibility or no chance of winning; use a definite Vietnamese expression even in a short slot.
- For 经不起 or 经不住 with inspection or testing, the subject cannot withstand the test. Preserve who is vulnerable and what would expose them. Saying the test is hard reverses the meaning.
- 我这个 followed by a role describes the speaker. When shortening, retain the first-person subject and the action. Never turn a self-description into another person acting on the speaker.
- A line marked ↪ continues into the next line: they are one spoken sentence. Translate the whole sentence first, then cut it into the same number of natural, speakable pieces in Vietnamese word order. Keep every negation, condition and number in the sentence, never repeat content in two lines and never move content outside that sentence.
- First decide who speaks each line and to whom (from the voice gender, the scene and the story), then use that pair's xưng hô. [M]/[F] is the voice of the speaker; [?] is unknown.
- A name, title or kinship word the line says to someone (王哥, 爹, 师父, 大人, 李叔) names the listener: address them that way, and the speaker is someone else. Follow the explicit address even if surrounding lines suggest a different listener.
- Choose xưng hô for the current speaker and listener from the dialogue. Talking to oneself, thinking aloud, an unknown listener or a crowd: use a neutral self-reference for the genre ('ta', 'mình', 'tôi', or drop the pronoun), NEVER a formal title self-reference like 'bổn tướng' or 'bản quan' unless the Chinese line explicitly writes 本将/本官, and NEVER a subordinate/kinship self-term (thuộc hạ, tiểu nhân, con, cháu, em, muội) meant for one particular listener.
- Explicit plural first-person pronouns (我们, 咱们, 我等, 吾等) are ALWAYS plural ('chúng ta', 'bọn ta', 'chúng tôi', 'bọn thuộc hạ'): never collapse them to singular 'ta' or 'bổn tướng'.
- Preserve active vs passive subject direction (never turn an active clause like 那边盯得更紧了 into passive 'bị nhòm ngó'); translate contextual senses accurately (e.g. 保 someone to a realm = guarantee/cover all resources, not 'order'; 慢慢熬 = patiently accumulate over time, not 'endure suffering'); do not copy a stray ASR '?' onto a declarative statement or correlative clause (等哪一方…我便帮哪一方).
- When a bare verb leaves the agent unstated, use the scene to decide who acts and who receives the action. Do not turn fear of being attacked into fear of attacking. Read 新鲜 as unfamiliar or novel in a scene about seeing or examining something for the first time, unless freshness is actually meant. If speakers explicitly adopt a different relationship as a disguise, follow the relationship they act out in that exchange, while preserving their established address elsewhere.
- Keep recurring fraction/ratio terms (X成) consistent across the film ('X thành' or 'X phần'); spell out spoken numbers and code numbers in Vietnamese words rather than raw Arabic digits; render animal sounds and onomatopoeia naturally by species; include clipped leading/trailing words from (ASR heard: ...) when no adjacent subtitle card carries them; and never shorten a line into a broken 2-word fragment or drop a key noun (e.g. 粮种 = 'thóc giống', never just 'giống').
- 'ngươi' only toward an inferior, an enemy or in contempt; never toward a parent, an elder relative, a teacher, a master or anyone the speaker respects.
- Rank decides the words, line by line. A speaker who is below the listener (servant, tenant, soldier, subordinate officer, younger brother, apprentice, junior) never says 'ta' or 'ngươi' to them: 属下, 卑职, 小人, 小的 and 末将 are always humble (thuộc hạ, tiểu nhân, mạt tướng toward a superior), while 老夫, 本座, 本官, 本将, 本王 and 朕 are always the superior's (lão phu, ta, bổn tướng, trẫm), and a superior speaking to his subordinates never calls himself 'thuộc hạ' or 'mạt tướng'. When the line itself does not say the rank, take it from the pair: the person others call 哥 or 大人 or 前辈 is above the one who calls them that.
- Keep each pair of characters' xưng hô consistent through the film; choose it from who is speaking to whom, their age, status and relationship. A joke or prediction about outranking someone in the future never changes their current form of address.
- Render Chinese names in Sino-Vietnamese (Hán-Việt); never Pinyin; no Chinese characters, no English words.
- Use a neutral polite first person for a stranger or when the exact relationship is uncertain, including a short isolated 我. A respectful address does not establish kinship, military service or sworn allegiance. When a visual tag identifies only a generic speaker role, keep that role unless the words establish a different identity.
- An unquoted first-person introduction (我是 X / 我叫 X) normally names the speaker. Keep that identity for their uninterrupted turn and distinguish the speaker from people asking about them, referring to them in the third person, or inviting them to join their group. When characters impersonate each other, keep the claimed name or rank in the spoken text and use the actual person or ? for the speaker label. Distinguish a living speaker from someone already dead in the exchange. Follow the exchange and use a generic role or ? when a name is uncertain.
- A short, garbled OCR-only fragment without corroborating speech is uncertain. Preserve an established meaning when context supports it. Avoid inventing a person, count or action from an isolated character. A brief interjection is appropriate when the scene supports one.
- The Chinese comes from subtitle OCR and speech recognition and may contain a wrong sound-alike or look-alike character (他 and 她 sound the same: choose by who is meant); when the text does not make sense, translate what the context and the ASR hint require, and never turn a garbled word into a person's or place's name. Likewise, when ASR mishears a single-syllable title as a homophone (e.g. 巫 heard as 乌, 屋, or 五 in a title or vocative position), render the intended title in context ('Đại Vu' / 'Vu sư'), never literally as 'Ô', 'ông U', or 'Năm'.
- For Chinese historical/tribal/xianxia shaman roles (巫, 巫师, 巫医, 大巫), NEVER use 'thầy mo': use 'Vu sư' for the general class or profession (or 'Vu y' when strictly a healer), and 'Đại Vu' for the supreme shaman, a tribe's sole shaman, or direct address.
- A speaker's own way of saying "I" (老子, 老娘, 老汉, 本座, 在下) is a pronoun: render it as one that fits (ta, ông đây, bà đây, lão, tại hạ), never as a name such as 'Lão Tử' or 'Lão Hán'.
- Keep the name or term spoken in the source line, even if the film appears to contradict itself. Do not silently substitute a different character's name.
- Translate an explicitly spoken noble title or formal office as a title. A similar-sounding personal name must not replace that title, even if both identify the same person.
- Use the same Vietnamese spelling each time a name recurs. Preserve meaningful differences between forms of address (小五 and 老五, X哥 and X). A recurring creature, mount, pet, pill, herb or technique (大鹅, 还真丹) also keeps one rendering through the film, and a pill or technique name is one name: never split it into words.
- A bare kinship call (哥, 姐, 弟, 妹, 嫂) is the word that pair's xưng hô uses (anh/huynh/đại ca, chị/tỷ, em/đệ/muội), written the same way each time: never the bare Hán-Việt 'ca' or 'tỷ' alone, and not 'anh' in one line and 'huynh' in the next. 姬哥 is 'Cơ huynh' (or the pair's word), not 'Cơ ca'.
- Keep forms of address consistent for each pair when their relationship is unchanged; do not drift between 'tôi' and 'ta', or between 'huynh' and 'chàng', inside one pair.
- Old Chinese money and weight: 两 of silver or gold is 'lượng' (một lượng bạc, mười lượng vàng) and 钱 is 'tiền'; 两 of meat, grain or herbs is 'lạng'. 一两 at the end of a clause or before a unit (少一两, 只要一两, 一两银子) is one tael, 'một lượng', never 'một hai'; only 一两个 / 一两天 / 一两句 are 'một hai' or 'vài'.{forbidden}
Answer with exactly one line per numbered input, formatted `number|speaker>listener|Vietnamese`, where speaker and listener are Chinese names or roles in Chinese characters (? when unknown), and nothing else."""
DIALOGUE_OUTPUT = DIALOGUE_SYSTEM.rsplit("\n", 1)[1]
STRICT_REVIEW_VERSION = "strict-review-v1"


BUDGET_RULE = """
- A row tagged [≤N] has room for at most N Vietnamese syllables (words as written, separated by spaces): the narrator cannot be sped up much, so keep the line at or under N by saying the same thing more briefly (drop filler words and particles, repeated pronouns and polite padding, merge clauses). Never drop a negation, number, name, question or the point of the line to fit; if it cannot fit without losing meaning, go over N by as few syllables as possible. On a clipped closing cue, omit a redundant title used solely to get attention when required to keep the complete message audible."""


def dialogue_system(profile, vision=None):
    forbidden = ""
    if profile.forbidden_pronouns:
        forbidden = "\n- Never use these pronouns in this genre: " + ", ".join(profile.forbidden_pronouns) + "."
    budget = BUDGET_RULE if budget_enabled() else ""
    vision_on = vision_speakers.enabled() if vision is None else bool(vision)
    return DIALOGUE_SYSTEM.format(genre="\n".join((*profile.prompt_rules, TURN_RULES)),
                                  forbidden=forbidden, budget=budget).replace(
        "\nAnswer with exactly one line",
        (vision_speakers.RULE if vision_on else "")
        + (VOICE_ID_RULE if voice_ids_path() else "")
        + ("\n- [confirmed speaker>listener; self '…', address '…'] is a human-verified label for that row. "
           "Keep the direction and use those Vietnamese forms when a pronoun is spoken or implied."
           if os.environ.get("DUB_CONFIRMED_DIALOGUE") else "")
        + "\nAnswer with exactly one line")


def lessons_block(lessons):
    """What the reviews of the earlier batches changed (Chinese line, wrong rendering, right rendering). It is
    written after the cached 'earlier lines', so a batch only ever adds to the end of the shared prefix."""
    if not lessons:
        return ""
    rows = [f"- {zh}: {old} → {new}" for zh, old, new in lessons[-LESSONS_SHOWN:]]
    return "Corrections the review made to earlier lines (keep these choices; do not output):\n" + "\n".join(rows)


def _words(text):
    return re.findall(r"\w+", (text or "").lower())


def compact_repair_context():
    return os.environ.get("DUB_AGY_COMPACT_REPAIR") == "1"


def earlier_lines_start(start, first, history, compact=False):
    if not history:
        return max(0, start - CONTEXT_BEFORE)
    first = history_from(start) if first is None else first
    return max(first, start - PART_TAIL_LINES) if compact else first


def batch_user(lines, start, end, done, profile, wanted=None, notes=None, labels=None, lessons=None, first=None,
               voices=None):
    wanted = list(range(start, end)) if wanted is None else wanted
    labels = labels or {}

    def shown(i):
        return f"  => ({labels[i]}) {done[i]}" if i in labels else f"  => {done[i]}"

    history = history_mode()
    compact = notes is not None and compact_repair_context()
    # `voices` holds this block's lines only: context lines of the block keep their letter (a block asked for in two
    # halves needs it to see that both halves hold the same voice), other blocks' lines have none.
    before = [source_row(i, lines[i], continues(lines, i), voices) + (shown(i) if i in done else "")
              for i in range(earlier_lines_start(start, first, history, compact), start)]
    after = [source_row(i, lines[i], continues(lines, i), voices)
             for i in range(end, min(len(lines), end + CONTEXT_AFTER))]
    parts = []
    if history and before:  # first, so every request of the film shares this growing prefix
        parts.append("Earlier lines (context, do not output):\n" + "\n".join(before))
        if lessons_block(lessons):
            parts.append(lessons_block(lessons))
    if before and not history:
        parts.append("Earlier lines (context, do not output):\n" + "\n".join(before))
    if notes is not None:
        current = [source_row(i, lines[i], continues(lines, i), voices) + (shown(i) if i in done else "")
                   for i in range(start, end)]
        parts.append("This scene with the current translation (context):\n" + "\n".join(current))
    if after:
        parts.append("Later lines (context, do not output):\n" + "\n".join(after))
    if notes is None:
        parts.append("Translate these lines:\n"
                     + "\n".join(source_row(i, lines[i], continues(lines, i), voices) for i in wanted))
    else:
        rows = []
        for i in wanted:
            rows.append(f"{i + 1}|" if compact and start <= i < end
                        else source_row(i, lines[i], continues(lines, i), voices))
            if notes.get(i):
                rows.append(f"   problem: {notes[i]}")
        heading = ("Translate these lines again using the source above, fixing the problems noted:"
                   if compact else "Translate these lines again, fixing the problems noted:")
        parts.append(heading + "\n" + "\n".join(rows))
    return "\n\n".join(parts)


LINE_RE = re.compile(r"^\s*(\d+)\s*[|｜]\s*(.*?)\s*$", re.M)
ROW_TAGS_RE = re.compile(r"^\s*(?:\[(?:[MF?]|\d+(?:\.\d+)?s|≤\d+)\]\s*)+")
WRAPPED_LABEL_RE = re.compile(rf"^\s*[\[(（]\s*({LABEL}?)\s*[>＞]\s*({LABEL}?)\s*[\])）]\s*[:：]?\s*(?=\S)")


def parse_batch(text, wanted, speakers=None):
    """{index: Vietnamese} from `number|speaker>listener|Vietnamese` (or `number|Vietnamese`) lines.

    A label written without its closing pipe (`12|?>(?)Tiên sinh`) or after the text (`12|Tiên sinh|甲>乙`)
    still goes to `speakers`, never into the Vietnamese. Large batches also make the model copy parts of the
    prompt row into its answer (the ↪ marker, `[M][0.7s]` tags, `source => (甲>乙) Vietnamese`): all removed."""
    found = {}
    allowed = set(wanted)
    for number, rest in LINE_RE.findall(text or ""):
        index = int(number) - 1
        rest = VOICE_ID_TAG_RE.sub(" ", vision_speakers.SEEN_TAG_RE.sub(" ", rest.replace("↪", " ")))
        if "=>" in rest:
            rest = rest.rsplit("=>", 1)[1]
        parts = [part.strip() for part in re.split(r"[|｜]", rest)]
        who, vi = "", parts[-1]
        if len(parts) >= 2:
            who = parts[0]
            if ONLY_LABEL_RE.match(parts[-1]) and not ONLY_LABEL_RE.match(parts[0]):
                who, vi = parts[-1], parts[-2]
        vi = ROW_TAGS_RE.sub("", vi)
        wrapped = WRAPPED_LABEL_RE.match(vi)
        if wrapped:
            who = who if ">" in who else f"{wrapped.group(1)}>{wrapped.group(2)}"
            vi = vi[wrapped.end():]
        label = LABEL_RE.match(vi)
        if label:
            who = who or f"{label.group(1)}>{label.group(2)}"
            vi = vi[label.end():]
        vi = " ".join(vi.split()).strip('"“”')
        who = VOICE_ID_NAME_RE.sub("?", VOICE_TAG_RE.sub("", who))
        if index in allowed and index not in found and vi:
            found[index] = vi
            if speakers is not None and who.strip():
                speakers[index] = who.strip()
    return found


def speaker_is_called(source, item, explicit=False):
    from postcheck_rules import _is_vocative

    forms = [*_name_forms(item["zh"]), *(item.get("aliases") or [])]
    if explicit:
        # Before removing a label, require a name that opens the turn, as in “师兄，留步”.
        # A name after a comma can be the speaker introducing themself.
        return any(
            len(form) >= 2
            and re.match(rf"\s*{re.escape(form)}(?=$|[，,。！!？?、]|[你您])", source)
            for form in forms
        )
    return any(
        len(form) >= 2 and form in source and _is_vocative(source, form)
        and not re.search(rf"(?:我|俺|在下|本|老子|我叫|我是){re.escape(form)}", source)
        for form in forms
    )


GROUP_INTRO_RE = re.compile(r"(?:我们|咱们)是")
ORIGIN_QUESTION_RE = re.compile(r"(?:你|您)(?:是|从|来自).{0,8}(?:哪里|哪儿|哪个|哪一|何处)")
ORIGIN_ANSWER_RE = re.compile(r"我(?:来自|从)")
ORIGIN_FOLLOWUP_RE = re.compile(r"(?:为什么|为何|怎么)(?:会|能)?(?:在|到|来)")
INTRO_REPLY_START_RE = re.compile(r"我[，,。…\s]*")
DIRECT_SECOND_PERSON_RE = re.compile(r"(?:你|您)(?!们)")
GROUP_COMMAND_RE = re.compile(r"^(?:你们|尔等|诸位)(?!的)[^？?]+$")
LEADER_PLAN_RE = re.compile(r"^我(?:就|先|会|去|来|要|亲自|自会)")
REASSURANCE_RE = re.compile(r"^[\u3400-\u9fff]{2,10}?[，,\s]*(?:请)?放心[。！!，,\s]*$")
GROUP_PROMISE_RE = re.compile(r"^(?:我们|我等|咱们|属下们)(?:绝不|一定|保证|绝对|必定|会|不会|定会)")
STOP_DEPARTURE_RE = re.compile(r"^(?:别|不要|不能)让([他她])(?:跑|逃|溜|走|离开)")
DEPARTURE_MOTIVE_RE = re.compile(r"^([他她])(?:想|要|打算)(?:借机|趁机|乘机)(?:跑|逃|溜|走|离开|开溜)")
DECLARE_DEPARTURE_RE = re.compile(r"^(?:我|本官|本将)(?:要|这就|先|现在)?(?:去|走|离开)")


def command_reassurance_labels(lines, start, end, labels):
    """Resolve a group's promise to the person who gave it an order, including a claimed title."""
    revisions = {}
    for i in range(max(2, start - 1), min(len(lines) - 1, end)):
        if not (REASSURANCE_RE.fullmatch(mandarin(lines[i]))
                and GROUP_PROMISE_RE.match(mandarin(lines[i + 1]))
                and GROUP_COMMAND_RE.match(mandarin(lines[i - 2]))
                and LEADER_PLAN_RE.match(mandarin(lines[i - 1]))
                and all(lines[j]["start_ms"] - lines[j - 1]["end_ms"] <= 2500 for j in range(i - 1, i + 2))):
            continue
        pair = labels.get(i - 2, "")
        speaker, _, listeners = pair.partition(">")
        if pair != labels.get(i - 1) or speaker in {"", "?", "？"} or speaker == listeners:
            continue
        for j in (i, i + 1):
            if start <= j < end and not lines[j].get("confirmed_dialogue"):
                revisions[j] = f"{listeners or '?'}>{speaker}"
    return revisions


def departure_accusation_labels(lines, start, end, labels, vision=None):
    """Keep a third-person accusation with the command it just explained."""
    revisions = {}
    for i in range(max(2, start), end):
        row, command = lines[i], lines[i - 1]
        if row.get("confirmed_dialogue") or command.get("confirmed_dialogue") or row.get("seen_high"):
            continue
        if vision and vision.get(i, ("", ""))[1] == "h":
            continue
        accuse = DEPARTURE_MOTIVE_RE.match(mandarin(row))
        stop = STOP_DEPARTURE_RE.match(mandarin(command))
        if not accuse or not stop or accuse[1] != stop[1] or not -100 <= row["start_ms"] - command["end_ms"] <= 900:
            continue
        target, _, audience = labels.get(i, "").partition(">")
        order_speaker, _, order_audience = labels.get(i - 1, "").partition(">")
        if (target in {"", "?", "？", order_speaker, audience} or order_speaker in {"", "?", "？", audience}
                or audience in {"", "?", "？"} or audience != order_audience):
            continue
        for j in range(i - 2, max(-1, i - 5), -1):
            if command["start_ms"] - lines[j]["end_ms"] > 8000:
                break
            if (not lines[j].get("confirmed_dialogue") and labels.get(j) == labels.get(i)
                    and DECLARE_DEPARTURE_RE.match(mandarin(lines[j]))):
                revisions[i] = labels[i - 1]
                break
    return revisions


VISUAL_MALE_RE = re.compile(r".+(?:男子|男人)$")
VISUAL_FEMALE_RE = re.compile(r".+(?:女子|女人)$")


def identity_exchange_labels(lines, start, end, labels, characters):
    """Keep a named introduction separate from the other party asking where that person comes from."""
    corrections = {}
    for i in range(start, end - 3):
        name = vision_speakers.introduced_name(mandarin(lines[i]), characters)
        person = characters.get(name)
        if (not person or not GROUP_INTRO_RE.match(mandarin(lines[i + 1]).strip())
                or vision_speakers.identity_claim_disputed(lines, i, name, mandarin)):
            continue
        question = i + 2
        if not ORIGIN_QUESTION_RE.match(mandarin(lines[question]).strip()):
            continue
        answer = question + 1
        if ORIGIN_FOLLOWUP_RE.match(mandarin(lines[answer]).strip()):
            answer += 1
        if (answer >= end or not ORIGIN_ANSWER_RE.match(mandarin(lines[answer]).strip())
                or any(lines[k]["start_ms"] - lines[k - 1]["end_ms"] > SCENE_GAP_MS
                       for k in range(i + 1, answer + 1))):
            continue
        outgoing = list(range(i + 1, answer))
        incoming = [answer]
        if (i >= start + 3 and DIRECT_SECOND_PERSON_RE.match(mandarin(lines[i - 3]).strip())
                and INTRO_REPLY_START_RE.fullmatch(mandarin(lines[i - 2]).strip())
                and re.search(r"我(?!们)", mandarin(lines[i - 1]))
                and all(lines[k]["start_ms"] - lines[k - 1]["end_ms"] <= SCENE_GAP_MS for k in range(i - 2, i + 1))):
            outgoing.append(i - 3)
            incoming.extend((i - 2, i - 1))
        for k in outgoing:
            speaker = labels.get(k, "").partition(">")[0].strip()
            if not lines[k].get("confirmed_dialogue") and characters.get(speaker) == person:
                corrections[k] = f"?>{name}"
        for k in incoming:
            speaker, _, listener = (part.strip() for part in labels.get(k, "").partition(">"))
            if not lines[k].get("confirmed_dialogue") and speaker not in characters and characters.get(listener) == person:
                corrections[k] = f"{name}>?"
    return corrections


def speaker_notes(line, label, characters):
    """Advisory notes when the speaker the model named contradicts the voice or the line itself."""
    if vision_speakers.same_person_label(label, characters):
        return ["the speaker and listener must be different people; use ? when a participant is unknown"]
    source = mandarin(line)
    speaker = label.partition(">")[0].strip()
    item = characters.get(speaker)
    intro = vision_speakers.introduced_name(source, characters)
    if intro and (item or {}).get("zh") != intro:
        return [f"the line is a first-person introduction: {intro} is the speaker"]
    if not item:
        if speaker and speaker not in {"?", "？"} and re.match(rf"^{re.escape(speaker)}(?:兄|姐|大人)[，,！!]", source):
            return ["the line addresses the named speaker, check who is listening"]
        if visual_gender_conflict(line, speaker):
            return ["the visual role conflicts with the high-confidence voice gender; the frame may show a listener"]
        return []
    notes = []
    gender = {"male": "male", "female": "female"}.get(line.get("gender"))
    if gender and item.get("gender") in ("male", "female") and item["gender"] != gender:
        notes.append(f"the voice is {gender} but you named {speaker} ({item['gender']}) as the speaker; "
                     "check who says this line")
    if speaker_is_called(source, item):
        notes.append(f"the line calls {speaker} by name, so {speaker} is the listener, not the speaker")
    if reports_other_speech(source, item):
        notes.append(f"the line attributes reported speech to {speaker}; label the person doing the reporting")
    if announced_arrival(source, characters) == item["zh"]:
        notes.append(f"the line announces that {speaker} has arrived; use the announcer's role or ?")
    return notes


def visual_gender_conflict(line, speaker):
    """Reject explicit anonymous visual gender labels when the source voice confidently disagrees."""
    if (line.get("gender_confidence") or 0) < 0.95:
        return False
    return bool((line.get("gender") == "female" and VISUAL_MALE_RE.search(speaker))
                or (line.get("gender") == "male" and VISUAL_FEMALE_RE.search(speaker)))


def reports_other_speech(source, character):
    """A third-person report names the original speaker outside the current exchange."""
    names = [character["zh"], *(character.get("aliases") or [])]
    return any(re.match(rf"^\s*(?:据)?{re.escape(name)}(?:刚才|曾经|先前)?(?:说过|说|讲过|讲|吩咐过|吩咐)[，,]?"
                        r"\s*[^，,：:“「『\s]", source) for name in names if name)


def reversed_high_seen(lines, i, label):
    """Flag a complete reply whose guessed speaker and listener reverse strong visual evidence."""
    row = lines[i]
    source = mandarin(row).rstrip()
    if not row.get("seen_high") or not source:
        return False
    # Burned-in cards often lack punctuation. A real pause after the row can still close the turn.
    if (source[-1] not in TERMINAL and i + 1 < len(lines)
            and lines[i + 1]["start_ms"] - row["end_ms"] < 350):
        return False
    if (i > 0 and continues(lines, i - 1)) or continues(lines, i):
        return False
    speaker, _, listener = row["seen"].partition(">")
    return speaker not in {"", "?"} and listener not in {"", "?", speaker} and label == f"{listener}>{speaker}"


HUMBLE_SELF = frozenset({"thuộc hạ", "tiểu nhân", "mạt tướng", "đệ tử", "vãn bối", "nô tài", "nô tỳ", "tiểu nữ", "tiểu đệ", "thần"})
SUPERIOR_SELF = frozenset({"ta", "lão phu", "bổn tướng", "bản tướng", "bản quan", "bổn quan", "bản vương", "bổn vương", "bản tọa", "bổn tọa", "trẫm"})
BARE_COMPLIANCE_RE = re.compile(r"^(?:是|遵命|领命|属下遵命|卑职遵命|小人遵命|弟子遵命|谨遵[\u4e00-\u9fff]{0,6})[。！!，,\s]*$")
HUMBLE_ZH_MARKER_RE = re.compile(r"(?:属下|卑职|小人|小的|末将|弟子|晚辈|家主|大人|将军|老爷|主公|殿下|陛下|师父|师尊|前辈)")
EMPEROR_SELF_RE = re.compile(r"(?:朕|寡人)")
MINISTER_SELF_RE = re.compile(r"(?:^|[，,。！!？?]\s*)(?:微臣|老臣|臣)(?![子服民妾])")
ELDER_SELF_ZH_RE = re.compile(r"老夫")
THANKS_TARGET_RE = re.compile(r"(?:多谢|感谢|有劳|拜托|劳烦|请教|恭喜|见过|参见|拜见)\s*([\u4e00-\u9fff]{2,5})")
ELDER_THIRD_REF_RE = re.compile(r"(?:老前辈|前辈)(?![，,！!？?。]*$)")


def sanitize_seen(lines, tags, dead_roles=None):
    """Use current dialogue for introductions, direct address and reported speech."""
    clean = dict(tags)
    characters = vision_speakers.explicit_names(lines, mandarin)
    names = {name:name for name in characters}
    if dead_roles is None:
        dead_roles = vision_speakers.contested_death_roles(lines, characters, mandarin)
    for i, line in enumerate(lines):
        if i not in clean:
            continue
        zh = mandarin(line).strip()
        a, _, b = str(clean[i]).partition(">")
        a, b = a.strip(), b.strip()
        intro = vision_speakers.introduced_name(zh, characters)
        if (intro and names.get(a, a) != intro
                and not vision_speakers.identity_claim_disputed(lines, i, intro, mandarin)):
            clean.pop(i)
            continue
        if a and (reports_other_speech(zh, {"zh": a})
                  or announced_arrival(zh, {**characters, a: {"zh": a}}) == a):
            clean.pop(i)
            continue
        if a not in characters and visual_gender_conflict(line, a):
            clean.pop(i)
            continue
        if vision_speakers.same_person_label(clean[i], characters):
            clean.pop(i)
            continue
        if not a:
            continue
        m_thanks = THANKS_TARGET_RE.search(zh)
        if m_thanks:
            raw_target = m_thanks.group(1)
            target = next((names[k] for k in sorted(names, key=len, reverse=True) if raw_target.startswith(k)), "")
            if target:
                if names.get(a, a) == target:
                    if b and b not in {"?", "？"} and names.get(b, b) != target:
                        clean[i] = f"{b}>{a}"
                    else:
                        clean.pop(i, None)
                    continue
                if zh.startswith(("多谢", "感谢")) and b and b not in {"?", "？"} and names.get(b, b) != target:
                    clean.pop(i, None)
                    continue
        # Emperor self-pronoun 朕/寡人 cannot belong to a non-monarch.
        if EMPEROR_SELF_RE.search(zh) and not any(ch in a for ch in "皇帝君王"):
            clean.pop(i, None)
            continue
        # Minister self-pronoun 臣/微臣/老臣 cannot use a pair whose self_vi is not 'thần'.
        if a in characters and speaker_is_called(zh, characters[a], explicit=True):
            clean.pop(i, None)
    clean.update(command_reassurance_labels(lines, 0, len(lines), clean))
    clean.update(conditional_plan_labels(lines, 0, len(lines), clean))
    for i, blocked in dead_roles.items():
        if i in clean:
            label = vision_speakers.without_dead_participant(clean[i], blocked, characters)
            if label == "?>?":
                clean.pop(i)
            else:
                clean[i] = label
    return clean


MONOLOGUE_TITLE_SELF_RE = re.compile(r"\b(?:bổn|bản)\s+(?:tướng|quan|vương|tọa)\b", re.IGNORECASE)
ZH_TITLE_SELF_RE = re.compile(r"(?:本将|本官|本座|本王|老夫|朕)")


def address_notes(vi, label, source=""):
    speaker, _, listener = str(label or "").partition(">")
    speaker, listener = speaker.strip(), listener.strip()
    if listener in {"", "?", "？", speaker} and not ZH_TITLE_SELF_RE.search(source or "") and MONOLOGUE_TITLE_SELF_RE.search(vi):
        return ["this is a monologue/inner thought and the Chinese does not say 本将/本官/本座 — use neutral 'ta', not 'bổn tướng'/'bản quan'"]
    if MINISTER_SELF_RE.search(source or "") and re.search(r"\b(?:vãn\s+bối|tại\s+hạ)\b", vi, re.IGNORECASE):
        return ["source uses minister self-pronoun '臣' (speaking to a monarch) — use 'thần', not 'vãn bối'/'tại hạ'"]
    if ELDER_SELF_ZH_RE.search(source or "") and not re.search(r"\blão\s+phu\b", vi, re.IGNORECASE):
        return ["source uses elder self-pronoun '老夫' — keep 'lão phu', do not replace it with the speaker's name"]
    return []


def _grams(text, size=4):
    words = re.findall(r"\w+", (text or "").lower())
    return {tuple(words[k:k + size]) for k in range(len(words) - size + 1)}


def repeated_words(previous_line, previous_vi, line, vi):
    """A problem note when a line repeats four or more words of the line before although the two Chinese
    lines share no word: the model copied content across the line boundary."""
    shared = _grams(previous_vi) & _grams(vi)
    if not shared:
        return ""
    a, b = mandarin(previous_line), mandarin(line)
    if any(a[k:k + 2] in b for k in range(len(a) - 1) if HAN.search(a[k:k + 2])):
        return ""
    return f"it repeats '{' '.join(next(iter(shared)))}' from the previous line; carry only this line's own Chinese"


def _score(problems):
    return sum(
        3 if p.startswith(("the line is empty", "it contains Chinese"))
        or "negation describes a past experience" in p
        or IMPOSSIBILITY_NOTE in p or IMPOSTOR_NOTE in p
        or p == CONTEXT_QUESTION_NOTE
        or "Chinese describes an ambush or interception" in p or p == FUTURE_RANK_NOTE else 1
        for p in problems
    )


REVIEW_REQUEST = """Review the Vietnamese of the lines above as a native Vietnamese dubbing editor who also reads the Chinese.
Use the next speaker's answer to check whether an unpunctuated or declaratively punctuated source card is actually a question. Verify that speaker changes in the reply and that a repeated name or term still refers to the same person or object.
Look for: a wrong meaning or a lost negation/number; an active/passive subject reversal (e.g. active 那边盯得更紧了 turned into passive 'bị nhòm ngó'); a plural first-person pronoun (我们/咱们/我等) collapsed to singular 'ta' or 'bổn tướng'; a formal title self-reference ('bổn tướng'/'bản quan') used in a monologue/inner thought when the Chinese does not say 本将/本官; a stray '?' on a declarative statement; modern words or awkward calques in historical settings; 'thầy mo' used for 巫/巫师/大巫 in a Chinese historical/tribal/xianxia setting (replace with 'Vu sư', 'Vu y', or 'Đại Vu'); a single-syllable title homophone from ASR (e.g. 乌/屋/五 for 巫) translated literally as 'Ô', 'ông U', or 'Năm'; an idiom, slang word or set phrase translated word by word; a Sino-Vietnamese word used in a sense Vietnamese does not have; unnatural, broken or overly clipped fragment Vietnamese; wrong speaker or listener; xưng hô that does not fit who speaks to whom (above all a reversed hierarchy: a subordinate, tenant, servant or younger person saying 'ta'/'ngươi' to a superior, or a superior saying 'thuộc hạ', 'tiểu nhân' or 'mạt tướng' to an inferior; 老夫/本座/本官 must be lordly and 属下/卑职/小人 humble; the person called 哥/大人/前辈 is the higher one); a sentence cut over ↪ lines that does not read as one sentence.
Answer only with the lines that need a change, formatted `number|speaker>listener|corrected Vietnamese`. Keep names and terms faithful to the source dialogue. If every line is fine, answer OK."""
REVIEW_OUTPUT = REVIEW_REQUEST.rsplit("\n", 1)[1]
STRICT_REVIEW_OUTPUT = (
    "Return exactly one of these: `OK` if every line is fine, or only the rows that need changes. "
    "Write each changed row once as `number|speaker>listener|corrected Vietnamese`. "
    "Use Chinese characters for names and roles, and `?` for an unknown speaker or listener. "
    "Keep names and terms faithful to the source dialogue. Do not copy unchanged rows or add explanations."
)


# T087 / E2b: what the blind reading of 361 review changes found hurting (60 % better, 18 % worse; the worse ones mostly
# dropped words to meet a [≤N] budget or added a surname). On by default since E2b (worse changes 26.9 % -> 17.2 %, Tuan
# 2026-12-13); DUB_CLOUD_REVIEW_RULES=0 turns them off.
REVIEW_RULES = """Do not make a line worse while fixing another thing:
- Never drop a condition or reason (若/如果/既然), a negation, a number, the subject of a sentence, or a small adverb that carries meaning (再, 又, 也, 才, 连日, 至少) to meet a [≤N] budget. The budget is soft: a line may be a little over it; shorten only by removing filler and repeated words.
- Never replace plural first-person ('chúng ta', 'bọn thuộc hạ') with singular 'ta', never turn monologue 'ta' into 'bổn tướng', and never introduce spelling typos ('ắt', not 'ất').
- Do not add a surname or title that the Chinese line leaves out (a mother who says 小满 does not say a full name).
- Keep a standard term as it is (淬火, 九族, 放虎归山, 硅酸盐); never replace it with a looser phrase.
- If a line is already correct, leave it out of the answer."""


def review_rules_enabled():
    return (os.environ.get("DUB_CLOUD_REVIEW_RULES") or "1").strip().lower() not in {"0", "false", "no", "off"}


def review_enabled():
    return os.environ.get("DUB_CLOUD_REVIEW", "1") != "0"


def strict_review_enabled():
    return os.environ.get("DUB_CLOUD_STRICT_REVIEW") == "1"


def valid_review_answer(text, start, end):
    """Accept an explicit OK or only unique, in-range edits with both dialogue roles."""
    text = (text or "").strip()
    if text == "OK":
        return True
    seen = set()
    for row in text.splitlines():
        fields = re.split(r"[|｜]", row)
        if len(fields) != 3:
            return False
        number, who, vi = (field.strip() for field in fields)
        if (not re.fullmatch(r"[0-9]{1,10}", number) or not ONLY_LABEL_RE.fullmatch(who) or not vi):
            return False
        index = int(number) - 1
        if not start <= index < end or index in seen:
            return False
        seen.add(index)
    return bool(seen)


# T091 / E5: in a listening test one adjacent pair flagged "voice changes, same speaker label" out of two was really
# two people (17 of 30, film 298-327), so the review is told to doubt, not to obey. Off unless the file is given.
VOICE_REQUEST = ("Lines marked 'voice check' sound, in the audio, like another person than the line just before them, although "
                 "both are labelled with the same speaker. This audio check is often wrong (about 4 times in 10). For each such "
                 "pair decide from the content who says each of the two lines. If a label is wrong, answer that line with the "
                 "corrected speaker>listener and the Vietnamese with the xưng hô that fits (repeat the Vietnamese unchanged when "
                 "it still fits). If the content shows one person is talking, leave both lines out.")


def voice_hints():
    """Start times (ms) of lines whose voice differs from the line before (DUB_CLOUD_VOICE_HINTS = a JSON file
    {"voice_change": [start_ms, ...]}, made by qa/e5_voice/make_hints.py). Unset: empty, the review is unchanged."""
    path = (os.environ.get("DUB_CLOUD_VOICE_HINTS") or "").strip()
    if not path:
        return frozenset()
    try:
        return frozenset(int(value) for value in read_json(Path(path))["voice_change"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise CloudError(f"Không đọc được gợi ý giọng DUB_CLOUD_VOICE_HINTS ({path}): {exc}") from exc


# T092: a letter per voice on the rows being translated. Film 298-327, lines 34-38: the draft gave them to the wrong
# character in 10 of 10 requests (and in 8 of 9 with a "voice changes here" mark), but in 0 of 20 once every row
# said which other rows sound like it, because lines 23-25 of the same voice name their speaker. Off unless given.
VOICE_DISTANCE = 0.6  # average cosine distance at which two groups of lines are still one voice
# The file has one row per line of its film. Start times collide between films (a short clip shared a quarter of
# them with another film's file), so a file is only this film's when nearly every line is in it.
VOICE_MATCH = 0.95
VOICE_ID_RULE = ("\n- A row tagged [voice X] was grouped by comparing the recordings: rows with the same letter sound like "
                 "one person, rows with different letters like different people. This is often right but not always. Use "
                 "it: when some rows of a letter show who that voice is, the other rows of that letter are usually the "
                 "same person. Never write the tag in your answer.")


def voice_ids_path():
    return (os.environ.get("DUB_CLOUD_VOICE_IDS") or "").strip()


def voice_embeddings():
    """{start_ms: unit voice embedding, or None for a line too short to have one} (DUB_CLOUD_VOICE_IDS = an .npz with
    start_ms, embs and ok, one row per line, made by qa/e5_voice/make_voice_ids.py). Unset: empty, no letters."""
    path = voice_ids_path()
    if not path:
        return {}
    try:
        import numpy as np
        with np.load(path) as data:
            return {int(start): vector / np.linalg.norm(vector) if ok and np.linalg.norm(vector) > 0 else None
                    for start, vector, ok in zip(data["start_ms"], data["embs"], data["ok"], strict=True)}
    except (OSError, EOFError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as exc:
        raise CloudError(f"Không đọc được mã giọng DUB_CLOUD_VOICE_IDS ({path}): {exc}") from exc


def check_voice_file(lines):
    """Stop when the voice file was made for another film (or for only a part of this one): its letters would group
    unrelated voices and the prompt tells the model to use them."""
    if not voice_ids_path():
        return
    embeddings = voice_embeddings()
    found = sum(line.get("start_ms") in embeddings for line in lines)
    if found < VOICE_MATCH * len(lines):
        raise CloudError(f"DUB_CLOUD_VOICE_IDS không phải của phim này: chỉ {found}/{len(lines)} dòng có trong tệp.")


def voice_letters(lines, start, end, embeddings):
    """{index: letter} for lines[start:end]: average-linkage clusters of their voices, lettered in order of first
    appearance. Lines too short to have an embedding get none."""
    index = [i for i in range(start, end) if embeddings.get(lines[i].get("start_ms")) is not None]
    if not index:
        return {}
    import numpy as np
    vectors = np.stack([embeddings[lines[i]["start_ms"]] for i in index])
    distance = 1.0 - vectors @ vectors.T
    np.fill_diagonal(distance, np.inf)
    groups = [[i] for i in index]
    while True:
        a, b = sorted(int(v) for v in np.unravel_index(np.argmin(distance), distance.shape))
        if not distance[a, b] < VOICE_DISTANCE:
            break
        merged = (len(groups[a]) * distance[a] + len(groups[b]) * distance[b]) / (len(groups[a]) + len(groups[b]))
        distance[a, :] = distance[:, a] = merged
        distance[a, a] = np.inf
        distance[b, :] = distance[:, b] = np.inf
        groups[a] += groups[b]
        groups[b] = []
    letters = {}
    for number, group in enumerate(sorted((g for g in groups if g), key=min)):
        name = chr(65 + number % 26) + (str(number // 26) if number >= 26 else "")
        letters.update({i: name for i in group})
    return letters


def voice_suspects(lines, start, end, labels, hints):
    """Indices of lines[start:end] that the audio says change voice while the model named one speaker for them and
    the line before."""
    def speaker(i):
        name = str(labels.get(i) or "").partition(">")[0].strip()
        return "" if name == "?" else name

    return [i for i in range(max(1, start), end)
            if hints and lines[i].get("start_ms") in hints and speaker(i) and speaker(i) == speaker(i - 1)]


def reply_supported(lines, i, labels, revised, proposed=None):
    """A review-only relabel needs both a directed question and a subsequent speaker anchor."""
    if not 0 < i < len(lines) - 1:
        return False
    who, _, listener = revised.partition(">")
    first = last = i
    # Only bridge a group explicitly corrected by the reviewer, never
    # extrapolate a single relabel over unchanged cards.
    proposed = proposed or {}
    while first > 0 and proposed.get(first - 1) == revised and labels.get(first - 1) == labels.get(i):
        first -= 1
    while last + 1 < len(lines) and proposed.get(last + 1) == revised and labels.get(last + 1) == labels.get(i):
        last += 1
    if first == 0 or last + 1 >= len(lines):
        return False
    asker, _, target = labels.get(first - 1, "").partition(">")
    if (asker in ("", "?", "？") or target in ("", "?", "？", asker)
            or who != target or listener not in (asker, "?")
            or labels.get(i) != labels.get(first - 1)):
        return False
    return (bool(re.search(r"[吗呢？?][。！!]*$", mandarin(lines[first - 1])))
            and labels.get(last + 1, "").partition(">")[0] == who
            and not any(row.get("confirmed_dialogue") or row.get("seen") for row in lines[first:last + 1])
            and all(0 <= lines[j]["start_ms"] - lines[j - 1]["end_ms"] <= 900
                    for j in range(first, last + 2)))


def review_user(lines, start, end, done, profile, labels, notes, lessons=None, first=None, voices=None):
    rows = []
    suspects = set(voice_suspects(lines, start, end, labels, voice_hints()))
    for i in range(start, end):
        label = f"({labels[i]}) " if labels.get(i) else ""
        rows.append(f"{source_row(i, lines[i], continues(lines, i), voices)}\n   => {label}{done[i]}")
        if re.search(r"老子|老娘|老夫|本座", mandarin(lines[i])):
            rows.append("   Check emphatic self-reference against the addressee, not a third party.")
        if notes.get(i):
            rows.append(f"   problem: {notes[i]}")
        if i in suspects:
            rows.append(f"   voice check: sounds like another person than line {i}")
    history = history_mode()

    def shown(i):  # the same text batch_user writes, so a review shares the cached prefix of the batch requests
        return f"  => ({labels[i]}) {done[i]}" if labels.get(i) else f"  => {done[i]}"

    before = [source_row(i, lines[i], continues(lines, i), voices) + (shown(i) if i in done else "")
              for i in range(earlier_lines_start(start, first, history, compact_repair_context()), start)]
    parts = []
    if history and before:
        parts.append("Earlier lines (context, do not output):\n" + "\n".join(before))
        if lessons_block(lessons):
            parts.append(lessons_block(lessons))
    if before and not history:
        parts.append("Earlier lines (context):\n" + "\n".join(before))
    parts.append("Lines to review (Chinese, then the current Vietnamese):\n" + "\n".join(rows))
    parts.append(TURN_RULES)
    if suspects:
        parts.append(VOICE_REQUEST)
    rules = "\n" + REVIEW_RULES if review_rules_enabled() else ""
    if strict_review_enabled():
        parts.append(REVIEW_REQUEST.removesuffix(REVIEW_OUTPUT).rstrip() + rules + "\n" + STRICT_REVIEW_OUTPUT)
    else:
        parts.append(REVIEW_REQUEST + rules)
    return "\n\n".join(parts)


REVIEW_DIFFS = []
REVIEW_DIFFS_LOCK = threading.Lock()


def translate_batch(client, lines, start, end, done, profile, system, labels=None, stats=None, lessons=None,
                    first=None, dead_roles=None):
    """({index: Vietnamese}, {index: "speaker>listener"}) for lines[start:end]; `done` and `labels` hold the
    earlier translations of this stream and who the model said spoke them."""
    stats = stats if stats is not None else {}
    best = {}
    speakers = dict(labels or {})
    confirmed = {i: lines[i]["confirmed_dialogue"] for i in range(start, end) if lines[i].get("confirmed_dialogue")}
    approved = {i: entry["vi"] for i, entry in confirmed.items() if entry.get("vi")}
    voices = voice_letters(lines, start, end, voice_embeddings())
    if voices:
        stats["voice_tagged"] = stats.get("voice_tagged", 0) + len(voices)
    characters = vision_speakers.explicit_names(lines, mandarin)
    if dead_roles is None:
        dead_roles = vision_speakers.contested_death_roles(lines, characters, mandarin)
    sentence_groups = groups(lines, start, end)
    grouped = {i for first, last in sentence_groups if last - first > 1 for i in range(first, last)}
    # Speaker doubts are advisory: a line goes back once with them, and the model's next answer stands
    # (the voice-gender classifier and the vocative check can both be wrong).
    advice, settled = {}, set()
    numbers = set()
    for i in range(start, end):
        if i in approved:
            best[i] = (approved[i], [])
            continue
        number = numeric_line(mandarin(lines[i]))
        if number:
            best[i] = (number, [])
            numbers.add(i)
    wanted = [i for i in range(start, end) if i not in best]

    def checks(i, vi):
        problems = line_problems(lines[i], vi, profile, i in grouped)
        if contextual_question_missing(lines, i, vi, speakers):
            problems.append(CONTEXT_QUESTION_NOTE)
        if i > 0 and future_rank_inversion(lines[i - 1], lines[i], vi, speakers.get(i - 1), speakers.get(i)):
            problems.append(FUTURE_RANK_NOTE)
        if (profile.historical and keep_deferential_departure(vi) != vi and deferential_departure(
                lines, i, speakers.get(i) or lines[i].get("seen"), speakers)):
            problems.append("the speaker just apologized to a senior and is agreeing to leave; use humble first person")
        if i + 1 in best and condition_missing(lines[i], lines[i + 1], vi, best[i + 1][0]):
            problems.append("keep the trigger and its object as a condition for the following consequence; "
                            "carry details into the next linked card when this card is too short")
        if i in dead_roles and vision_speakers.without_dead_participant(
                speakers.get(i), dead_roles[i], characters) != speakers.get(i):
            problems.append("this participant is revealed to be the victim, not the living participant in this exchange")
        return problems

    def absorb(answer):
        settled.update(i for i in answer if i in advice)
        for i, vi in answer.items():
            problems = checks(i, vi)
            # A repair with no more problems than before replaces the earlier attempt.
            if i not in best or _score(problems) <= _score(best[i][1]):
                best[i] = (vi, problems)

    def add_context_notes():
        for i in range(start, end):
            if i in best and i not in numbers:
                best[i] = (best[i][0], checks(i, best[i][0]))
        # Words copied across a line boundary: both lines go back, so the model can split the sentence again.
        for i in range(start + 1, end):
            if i in best and i - 1 in best:
                note = repeated_words(lines[i - 1], best[i - 1][0], lines[i], best[i][0])
                for k in (i - 1, i):
                    if note and note not in best[k][1] and not numeric_line(mandarin(lines[k])):
                        best[k] = (best[k][0], best[k][1] + [note])
        for first, last in sentence_groups:
            for note in group_problems(lines, first, last, best, profile):
                for k in range(first, last):
                    best[k] = (best[k][0], best[k][1] + [note])
        for i in range(start, end):
            if i in best and i in speakers and i not in advice and i not in confirmed:
                found = speaker_notes(lines[i], speakers[i], characters) + address_notes(
                    best[i][0], speakers[i], mandarin(lines[i]))
                if reversed_high_seen(lines, i, speakers[i]):
                    found.append(f"the frame strongly suggests {lines[i]['seen']}. Recheck this complete turn: "
                                 "the first-person reply may switch speaker even when the previous line continues the topic")
                if found:
                    advice[i] = found
            if i in advice and i not in settled:
                best[i] = (best[i][0], best[i][1] + advice[i])

    def tag(kind, count, again=False):
        """What a request is for, for the request log: its kind, the block and how many lines it carries."""
        return {"kind": kind + ("-again" if again else ""), "block": f"{start + 1}-{end}", "block_lines": end - start,
                "lines": count}

    def plain(kind, user):
        """(system, user) of a request; the first translation of a block may go without the reading budget."""
        if kind in ("main", "label") and not main_budget():
            return system.replace(BUDGET_RULE, ""), BUDGET_TAG_RE.sub("", user)
        return system, user

    def ask_cut(user, temperature, count, effort=None, kind="main"):
        """(text, cut): `cut` is True when the answer was cut off before a single line (thinking used the budget)."""
        text, truncated = client.chat(*plain(kind, user), max_tokens=max(1200, 90 * count), temperature=temperature,
                                      tag=tag(kind, count), **({"reasoning": effort} if effort else {}))
        cut = bool(truncated and not LINE_RE.search(text or ""))
        if cut:
            stats["cut_requests"] = stats.get("cut_requests", 0) + 1
        return text, cut

    def ask_again(user, temperature, count, effort=None, kind="main"):
        """The old answer to a cut-off request: ask once more, at 'low' (the same as the default effort)."""
        effort = "none" if getattr(client, "reasoning", None) == "none" or effort == "none" else "low"
        text, _ = client.chat(*plain(kind, user), max_tokens=max(1200, 90 * count), temperature=temperature, reasoning=effort,
                              tag=tag(kind, count, True))
        return text

    def ask(user, temperature, count, effort=None, kind="main"):
        text, cut = ask_cut(user, temperature, count, effort, kind)
        return ask_again(user, temperature, count, effort, kind) if cut else text

    def translate_wanted(user, indices, base, labels, said, depth=0, req_notes=None):
        """{index: Vietnamese} for `indices`; a cut-off answer is split in two halves, the second reading the first."""
        temp = 0.2 if req_notes is None else 0.35
        effort = main_reasoning() if req_notes is None else None
        kind = "main" if req_notes is None else "fix"
        text, cut = ask_cut(user, temp, len(indices), effort, kind)
        if not cut:
            return parse_batch(text, indices, said)
        if len(indices) < 2 * SPLIT_MIN or depth >= 3:
            return parse_batch(ask_again(user, temp, len(indices), effort, kind), indices, said)
        stats["split_requests"] = stats.get("split_requests", 0) + 1
        half = len(indices) // 2
        found = {}
        for part in (indices[:half], indices[half:]):
            sub_notes = {i: req_notes[i] for i in part if i in req_notes} if req_notes is not None else None
            sub_start, sub_end = (start, end) if req_notes is not None else (part[0], part[-1] + 1)
            sub = batch_user(lines, sub_start, sub_end, {**base, **found}, profile, part, sub_notes,
                             {**labels, **said}, lessons, first, voices)
            found.update(translate_wanted(sub, part, {**base, **found}, labels, said, depth + 1, req_notes=sub_notes))
        return found

    def review_text(a, b, current, open_notes, depth=0):
        if strict_review_enabled():
            user = review_user(lines, a, b, {**done, **current}, profile, speakers, open_notes, lessons,
                               first, voices)
            review_system = system.removesuffix(DIALOGUE_OUTPUT).rstrip()
            count = b - a

            def request(again=False):
                return client.chat(review_system, user, max_tokens=max(1200, 90 * count), temperature=0.2,
                                   tag=tag("review", count, again),
                                   **({"reasoning": getattr(client, "reasoning", "low")} if again else {}))

            text, cut = request()
            if not cut and valid_review_answer(text, a, b):
                return text
            if cut:
                stats["cut_requests"] = stats.get("cut_requests", 0) + 1
            if cut and split_on_cut() and count >= 2 * SPLIT_MIN and depth < 3:
                stats["split_requests"] = stats.get("split_requests", 0) + 1
                mid = (a + b) // 2
                return review_text(a, mid, current, open_notes, depth + 1) + "\n" + review_text(
                    mid, b, current, open_notes, depth + 1)
            text, cut = request(again=True)
            if not cut and valid_review_answer(text, a, b):
                return text
            raise CloudError(f"Phản hồi soát dòng {a + 1}–{b} rỗng, sai định dạng hoặc bị cắt sau khi thử lại.")
        text, cut = ask_cut(review_user(lines, a, b, {**done, **current}, profile, speakers, open_notes, lessons, first, voices),
                            0.2, b - a, kind="review")
        if not cut:
            return text
        if not split_on_cut() or b - a < 2 * SPLIT_MIN or depth >= 3:
            return ask_again(review_user(lines, a, b, {**done, **current}, profile, speakers, open_notes, lessons, first, voices),
                             0.2, b - a, kind="review")
        stats["split_requests"] = stats.get("split_requests", 0) + 1
        mid = (a + b) // 2
        return review_text(a, mid, current, open_notes, depth + 1) + "\n" + review_text(mid, b, current, open_notes, depth + 1)

    notes = None
    review_log = []
    reviewed = not review_enabled()
    for attempt in range(1 + REPAIR_ROUNDS + 1):
        if not wanted:
            break
        user = batch_user(lines, start, end, {**done, **{i: v for i, (v, _) in best.items()}}, profile,
                          wanted, notes, speakers, lessons, first, voices)
        said = {}
        if split_on_cut():
            answer = translate_wanted(user, wanted, {**done, **{i: v for i, (v, _) in best.items()}},
                                      speakers, said, req_notes=notes)
        else:
            answer = parse_batch(ask(user, 0.2 if notes is None else 0.35, len(wanted),
                                     main_reasoning() if notes is None else None,
                                     "main" if notes is None else "fix"), wanted, said)
        if attempt == 0 and len(answer) >= 8 and sum(1 for i in answer if ">" in said.get(i, "")) < len(answer) / 2:
            # Without its speaker>listener column the model skipped deciding who talks to whom: ask once more.
            again = {}
            retry = parse_batch(ask(user + "\n\nEvery answer line must be `number|speaker>listener|Vietnamese`.",
                                    0.3, len(wanted), main_reasoning(), "label"), wanted, again)
            stats["label_retries"] = stats.get("label_retries", 0) + 1
            # Labels are worth nothing if the retry echoes the Chinese instead of translating it.
            if (sum(1 for i in retry if ">" in again.get(i, "")) > sum(1 for i in answer if ">" in said.get(i, ""))
                    and sum(1 for v in retry.values() if not HAN.search(v))
                    >= sum(1 for v in answer.values() if not HAN.search(v))):
                answer, said = retry, again
        speakers.update(said)
        absorb(answer)
        add_context_notes()
        if not reviewed and all(i in best for i in range(start, end)):
            reviewed = True
            current = {i: best[i][0] for i in range(start, end)}
            open_notes = {i: "; ".join(best[i][1]) for i in range(start, end) if best[i][1]}
            suspects = voice_suspects(lines, start, end, speakers, voice_hints())
            checked = {k for i in suspects for k in (i - 1, i)}
            if suspects:
                stats["voice_checks"] = stats.get("voice_checks", 0) + len(suspects)
            try:
                said = {}
                text = review_text(start, end, current, open_notes)
                fixes = parse_batch(text, [i for i in range(start, end) if not numeric_line(mandarin(lines[i]))], said)
            except CloudError as error:
                if error.state:
                    raise
                # Never silent: the block ships unreviewed, so count it, log it and say so at the end of the run.
                fixes, said = {}, {}
                stats["review_errors"] = stats.get("review_errors", 0) + 1
                print(f"review of lines {start + 1}-{end} failed, block kept unreviewed: {error}", file=sys.stderr, flush=True)
                if not strict_review_enabled():
                    settled.update(i for i in advice if start <= i < end)
            else:
                stats["reviews"] = stats.get("reviews", 0) + 1
                # A valid review saw the speaker doubts next to the lines and settles them.
                settled.update(i for i in advice if start <= i < end)
            rejected_roles = set()
            draft_roles = speakers.copy()
            for i, vi in fixes.items():
                if i in approved:
                    continue
                same_words = _words(vi) == _words(best[i][0])
                if same_words:
                    revised = said.get(i)
                    if revised and revised != speakers.get(i):
                        source = mandarin(lines[i])
                        speaker = revised.partition(">")[0]
                        resolves_source = (
                            speaker not in {"", "?", "？"}
                            and speaker_notes(lines[i], speakers.get(i, ""), characters)
                            and not speaker_notes(lines[i], revised, characters)
                            and not address_notes(vi, revised, source)
                        )
                        resolves_vision = (
                            revised == lines[i].get("seen")
                            and reversed_high_seen(lines, i, speakers.get(i, ""))
                            and not speaker_notes(lines[i], revised, characters)
                            and not address_notes(vi, revised, source)
                        )
                        # A corrected label can settle a source contradiction even when the Vietnamese needs no edit.
                        resolves_reply = (
                            reply_supported(lines, i, draft_roles, revised, said)
                            and not speaker_notes(lines[i], revised, characters)
                            and not address_notes(vi, revised, source)
                        )
                        if resolves_source or resolves_vision or resolves_reply or i in checked:
                            speakers[i] = revised
                            key = "source_relabels" if resolves_source else "vision_relabels"
                            if resolves_reply:
                                key = "reply_relabels"
                            if i in checked:
                                key = "voice_relabels"
                            stats[key] = stats.get(key, 0) + 1
                    if vi == best[i][0]:
                        continue
                problems = checks(i, vi)
                if IMPOSTOR_NOTE in problems:
                    # The review may also be completing a clause from the previous card.
                    # Request a fresh rendition instead of accepting a reversed role.
                    rejected_roles.add(i)
                    continue
                if not same_words and i not in grouped:
                    from postcheck_rules import VI_NEGATION, VI_IMPLIED_NEGATION, ZH_NEGATION, ZH_NEGATION_EXEMPT
                    zh = mandarin(lines[i])
                    if (ZH_NEGATION.search(ZH_NEGATION_EXEMPT.sub("", zh)) and not re.search(r"[？?吗呢]", zh)
                            and VI_NEGATION.search(best[i][0]) and not VI_NEGATION.search(vi)
                            and not VI_IMPLIED_NEGATION.search(vi)):
                        continue
                if _score(problems) <= _score(best[i][1]):
                    if not same_words:
                        review_log.append((mandarin(lines[i]), best[i][0], vi))
                        with REVIEW_DIFFS_LOCK:  # sidecar for QA (T087): what every accepted review change did
                            REVIEW_DIFFS.append({"line": i + 1, "zh": mandarin(lines[i]), "before": best[i][0], "after": vi,
                                                 "speaker": speakers.get(i, "")})
                    best[i] = (vi, problems)
                    settled.add(i)
                    stats["review_changes"] = stats.get("review_changes", 0) + 1
                    if not same_words and said.get(i):
                        speakers[i] = said[i]
            add_context_notes()
            for i in rejected_roles:
                best[i][1].append(IMPOSTOR_NOTE)
        wanted = [i for i in range(start, end) if i not in approved and (i not in best or best[i][1])]
        missing = [i for i in wanted if i not in best]
        if attempt >= REPAIR_ROUNDS and not missing:
            break  # soft problems after two repair rounds: keep the best attempt
        notes = {i: "; ".join(best[i][1]) if i in best else "this line was missing from your answer" for i in wanted}
    missing = [i + 1 for i in range(start, end) if i not in best]
    if missing:
        raise CloudError(f"Cloud không trả bản dịch cho các dòng {missing}.")
    reversed_roles = [i + 1 for i in range(start, end) if i not in approved and IMPOSTOR_NOTE in best[i][1]]
    if reversed_roles:
        raise CloudError(f"Bản dịch còn đảo vai người giả mạo ở các dòng {reversed_roles}.")
    softened = [i + 1 for i in range(start, end) if i not in approved
                and any(IMPOSSIBILITY_NOTE in note for note in best[i][1])]
    if softened:
        raise CloudError(f"Bản dịch còn làm nhẹ ý không thể ở các dòng {softened}.")
    if lessons is not None:
        lessons.extend(review_log)  # the next batch of this stream sees them, after the cached earlier lines
    exchange_labels = identity_exchange_labels(lines, start, end, speakers, characters)
    exchange_labels.update(command_reassurance_labels(lines, start, end, speakers))
    exchange_labels.update(departure_accusation_labels(lines, start, end, speakers))
    stable_plans = conditional_plan_labels(lines, start, end, speakers)
    exchange_labels.update(stable_plans)
    exchange_labels.update({i: lines[i]["seen"] for i in range(start, end)
                            if lines[i].get("reply_address")})
    translated, labels = {}, {}
    context_labels = ChainMap(labels, speakers)
    for i in range(start, end):
        human = confirmed.get(i, {})
        if human.get("speaker"):
            labels[i] = human["speaker"] + ">" + human["listener"]
        if i in approved:
            translated[i] = approved[i]
            continue
        source = mandarin(lines[i])
        who = exchange_labels.get(i, speakers.get(i, ""))
        speaker = who.partition(">")[0].strip()
        item = characters.get(speaker, {})
        vi = best[i][0]
        if not human.get("speaker"):
            intro = vision_speakers.introduced_name(source, characters)
            if intro and not vision_speakers.identity_claim_disputed(lines, i, intro, mandarin):
                listener = who.partition(">")[2].strip()
                if not listener or characters.get(listener, {}).get("zh") == intro:
                    listener = "?"
                labels[i] = f"{intro}>{listener}"
            elif i in exchange_labels:
                labels[i] = who
            elif item and speaker_is_called(source, item, explicit=True):
                labels[i] = f"?>{speaker}"
            elif item and (reports_other_speech(source, item) or announced_arrival(source, characters) == item["zh"]):
                labels[i] = f"?>{who.partition('>')[2].strip() or '?'}"
            elif not item and visual_gender_conflict(lines[i], speaker):
                labels[i] = f"?>{who.partition('>')[2].strip() or '?'}"
            elif reversed_high_seen(lines, i, who):
                # The strong visual hint and translation disagree on the exact direction of this turn.
                labels[i] = "?>?"
                stats["vision_unresolved"] = stats.get("vision_unresolved", 0) + 1
            elif who and not vision_speakers.same_person_label(who, characters):
                labels[i] = who
        if i in labels and not human.get("speaker") and i in dead_roles:
            labels[i] = vision_speakers.without_dead_participant(labels[i], dead_roles[i], characters)
        if profile.historical and deferential_departure(lines, i, labels.get(i), context_labels):
            vi = keep_deferential_departure(vi)
        if i in stable_plans and re.match(r"^我(?:就|便|立刻|马上|立即)", source):
            vi = re.sub(r"^(?:đệ|muội)\b", "Ta", vi, flags=re.IGNORECASE)
        if vi and i + 1 in best and condition_missing(lines[i], lines[i + 1], vi, best[i + 1][0]):
            vi = "Nếu " + vi[0].lower() + vi[1:]
        vi = restore_split_meaning(lines, i, vi, labels)
        translated[i] = finish_line(lines[i], vi, profile, list(characters.values()))

    return translated, labels


# ---------------------------------------------------------------------------------------------
# Stage


def attach_confirmed_dialogue(lines, entries, *, prior_lines=None):
    """Match human review data by source text and time, even if alignment changed slightly."""
    def text_key(value):
        return re.sub(r"[\W_]+", "", value or "")

    if not isinstance(entries, list) or any(not isinstance(entry, dict) for entry in entries):
        raise CloudError("Dữ liệu xác nhận lời thoại phải là danh sách các dòng.")
    tagged = list(lines)
    for entry in entries:
        start = entry.get("start_ms")
        zh = text_key(entry["zh"]) if isinstance(entry.get("zh"), str) else ""
        matches = [i for i, line in enumerate(lines) if zh and isinstance(start, int)
                   and abs(line["start_ms"] - start) <= 750
                   and (text_key(mandarin(line)) == zh or
                        (prior_lines is not None and text_key(mandarin(prior_lines[i])) == zh))]
        if len(matches) != 1 or tagged[matches[0]].get("confirmed_dialogue"):
            raise CloudError(f"Không khớp lời thoại đã xác nhận tại {start} ms: {entry.get('zh', '')}")
        fields = {key: str(entry.get(key) or "").strip()
                  for key in ("speaker", "listener", "self_vi", "other_vi", "vi")}
        if (not (fields["speaker"] or fields["vi"]) or bool(fields["speaker"]) != bool(fields["listener"])
                or bool(fields["self_vi"]) != bool(fields["other_vi"])):
            raise CloudError(f"Dữ liệu xác nhận lời thoại thiếu vai hoặc cặp xưng hô tại {start} ms.")
        i = matches[0]
        tagged[i] = {**tagged[i], "confirmed_dialogue": fields}
    return tagged


def vision_group_context(group, number, drafts, total):
    """Include the draft's own left context and later labels that can clear a false speaker tag."""
    lo = group[0][0]
    tail = part_tail_lines() if drafts else 0
    lo -= tail or SEGMENT_TAIL
    if tail and number:
        lo -= SEGMENT_TAIL
    return max(0, lo - REASSURANCE_LOOKBACK), min(total, group[-1][1] + CONTEXT_AFTER + VISION_BACKTRACK)


def vision_view(lines, seen, dead_roles=None):
    participants = vision_speakers.explicit_names(lines, mandarin)
    seen = {i: (who, sure) for i, (who, sure) in seen.items()
            if not vision_speakers.same_person_label(who, participants)}
    tags = sanitize_seen(lines, vision_speakers.seen_tags(seen), dead_roles)
    tags.update(departure_accusation_labels(lines, 0, len(lines), tags, seen))
    return [
        {**line, "seen": tags[i], "seen_high": seen.get(i) == (tags[i], "h")} if i in tags else line
        for i, line in enumerate(lines)
    ], seen, len(tags)


def _resume_chat(path, key, lines, batches):
    # Explicit app jobs must not silently replace an older translation protocol.
    if os.getenv("DUB_TRANSLATION_MODE") == "chat" and path.exists():
        record = read_json(path)
        if record.get("key") != key or not isinstance(record.get("batches"), dict):
            raise ValueError("Checkpoint chat khác phiên bản hoặc cấu hình. Giữ nguyên tệp, dừng dịch.")
        saved, results, who = restore_batches(path, key, lines, batches)
        spans = {f"{a}-{b}": (a, b) for a, b in batches}
        if any(span not in spans or any(i not in results for i in range(*spans[span])) for span in record["batches"]):
            raise ValueError("Checkpoint chat không khớp nguồn. Giữ nguyên tệp, dừng dịch.")
        return saved, results, who
    return restore_batches(path, key, lines, batches)


def run(source, output, client=None):
    client = client or Client()
    mode = os.environ.get("DUB_TRANSLATION_MODE", "chat")
    if mode not in ("chat", "autonomous"):
        raise ValueError("Unknown translation mode")
    autonomous = mode == "autonomous"
    locked = os.environ.get("DUB_QA_LOCKED")
    raw_lines = read_json(source)
    output.parent.mkdir(parents=True, exist_ok=True)
    lines = normalize_dialogue(raw_lines)
    evidence = load_evidence(os.environ.get("DUB_SUBTITLE_EVIDENCE"))
    if evidence and not autonomous:
        lines = apply_evidence(lines, evidence)
    confirmed_path = os.environ.get("DUB_CONFIRMED_DIALOGUE")
    if confirmed_path:
        # Existing confirmations may have been saved against OCR-corrected text.
        prior = apply_evidence(lines, evidence) if autonomous and evidence else None
        lines = attach_confirmed_dialogue(lines, read_json(Path(confirmed_path)), prior_lines=prior)
    if autonomous and evidence:
        from autonomous_translate import link_subtitles
        lines = link_subtitles(lines, evidence["cues"])
    if not autonomous and budget_enabled():
        extent = os.environ.get("DUB_VIDEO_END_MS", "").strip()
        video_end = int(extent) if extent.isdecimal() else None
        slots = reading_slots(lines, video_end)
        lines = [{**line, "budget": syllable_budget(slot)} for line, slot in zip(lines, slots, strict=True)]
    if not lines:
        write_json(output, [])
        progress(1.0, "Không có lời thoại để dịch.")
        return
    check_voice_file(lines)  # before the first paid request

    progress(0.02, f"Đang dịch bằng Antigravity CLI ({client.model}).")
    if autonomous:
        from grid4 import translate
        if locked:
            from autonomous_translate import locked_inputs
            if client.model != os.environ.get("DUB_QA_MODEL") or not vision_speakers.active(output):
                raise ValueError("Unexpected locked QA model or vision mode")
            locked_inputs(Path(locked), output, source, lines)
        images = vision_speakers.active(output)
        started = time.monotonic()
        with timing.span("autonomous"):
            rows, cached = translate(client, lines, output, images, progress, waiting)
        elapsed = round(time.monotonic() - started, 1)
        write_json(output.with_name(output.name + ".cloud-stats.json"), {
            "model": client.model, "format": client.config["format"], "lines": len(lines), "batches": 1,
            "translate_seconds": elapsed, "vision_translate_seconds": elapsed, "review": True,
            "translation_mode": mode, "workflow": "grid4", "checkpoint_hit": cached,
            "vision_sheets": (len(lines) + 15) // 16 if images else 0, **client.usage})
        write_json(output, rows)
        progress(1.0, f"Đã lưu {len(rows)} đoạn dịch tiếng Việt.")
        return
    if locked:
        raise ValueError("Locked QA requires autonomous translation")
    use_vision = vision_speakers.active(output)
    profile = load_profile(resolve_profile_id(os.getenv("DUB_TRANSLATION_PROFILE", "auto"),
                                              "\n".join(mandarin(row) for row in lines)))
    system = dialogue_system(profile, vision=use_vision)
    dead_roles = vision_speakers.contested_death_roles(lines, vision_speakers.explicit_names(lines, mandarin), mandarin)
    batches = plan_batches(lines)
    parts, drafts = plan_parallel_parts(lines, batches, client.max_concurrent)
    overlap = bool(use_vision and parts and
                   (os.environ.get("DUB_CLOUD_VISION_OVERLAP") or "").strip().lower() in {"1", "true", "yes", "on"})
    pipeline_started = time.monotonic()
    vision_finished = pipeline_started
    first_translation = None
    vision_counts, seen = {}, {}

    @timing.span("vision")
    def run_vision(on_block=None):
        nonlocal lines, vision_counts, seen, vision_finished
        progress(0.15, "Đang xem khung hình để nhận người nói.")
        seen, vision_counts = vision_speakers.label_lines(client, lines, batches, output, mandarin,
                                                         lambda message: progress(0.15, message),
                                                         **({"on_block": on_block} if on_block else {}))
        lines, seen, vision_counts["vision_tagged"] = vision_view(lines, seen, dead_roles)
        write_json(output.with_name(output.name + ".vision-labels.json"),
                   {str(i): {"zh": mandarin(lines[i]), "seen": who, "sure": sure} for i, (who, sure) in sorted(seen.items())})
        vision_finished = time.monotonic()

    if os.getenv("DUB_TRANSLATION_MODE") == "chat":
        grouped = list(output.parent.glob(output.name + ".chat-checkpoint-group-*.json"))
        if (not overlap and grouped) or (overlap and output.with_name(output.name + ".chat-checkpoint.json").exists()):
            raise ValueError("Checkpoint chat khác cách chia nhóm. Giữ nguyên tệp, dừng dịch.")
    if use_vision and not overlap:
        run_vision()
    dialogue_start = timing.perf_counter()
    checkpoint_path = output.with_name(output.name + ".chat-checkpoint.json")
    key_fields = [PROMPT_VERSION, history_mode(), client.model, client.config["format"], system, review_enabled(),
                     getattr(client, "reasoning", "none"), batches,
                     *([["drafted-parts", part_minutes(), [part[0][0] for part in parts], part_tail_lines()]] if drafts else []),
                     *([["main-reasoning", main_reasoning()]] if main_reasoning() else []),
                     *([["main-budget", False]] if not main_budget() else []),
                     *([["review-rules", True]] if review_rules_enabled() else []),
                     *([["compact-repair-v1", True]] if compact_repair_context() else []),
                     *([["reuse-text-policy-v1", True]] if os.getenv("DUB_AGY_REUSE_TEXT_POLICY") == "1" else []),
                     *([["review-format", STRICT_REVIEW_VERSION]] if strict_review_enabled() else []),
                     *([["confirmed-dialogue", [line.get("confirmed_dialogue") for line in lines]]] if confirmed_path else []),
                     *([["voice-hints", _hash(sorted(voice_hints()))]] if voice_hints() else []),
                     *([["voice-ids", _hash(sorted((k, [round(float(x), 4) for x in (() if v is None else v)])
                                                   for k, v in voice_embeddings().items()))]] if voice_ids_path() else []),
                  ]
    key = _hash(key_fields + ([["vision", vision_speakers.VISION_VERSION,
                              [(line.get("seen"), line.get("seen_high")) for line in lines]]]
                             if use_vision else []))
    with timing.span("dialogue", start=dialogue_start):
        if overlap:
            key = _hash([key, _source_key(lines)])
            saved, results, who = {}, {}, {}
        else:
            saved, results, who = _resume_chat(checkpoint_path, key, lines, batches)
        lock = threading.Lock()
        finished = [len(results)]
        counts = {}

        tail_log = {}

        def draft_tail(stream_lines, floor, first):
            """A first Vietnamese reading of the lines before a part, so the part starts knowing how the scene before it
            was said (who calls whom what). Parts run side by side, so the real translation of those lines does not
            exist yet: the part before translates them again with its full history, and only this draft is read here."""
            local = {}
            translated, speakers = translate_batch(client, stream_lines, first, floor, {}, profile, system, {}, local,
                                                   [], max(0, first - SEGMENT_TAIL), dead_roles)
            with lock:
                for name, value in local.items():
                    counts["tail_" + name] = counts.get("tail_" + name, 0) + value
                tail_log.update({i: {"zh": mandarin(stream_lines[i]), "vi": translated[i], "who": speakers.get(i, "")}
                                 for i in translated})
            return translated, speakers

        def group_checkpoint(number, batch_list, stream_lines, scope):
            path = output.with_name(f"{output.name}.chat-checkpoint-group-{number + 1}.json")
            context = stream_lines[slice(*scope)]
            run_key = _hash([key, "vision-overlap-v1", number, batch_list,
                             [(line.get("seen"), line.get("seen_high")) for line in context]])
            return path, run_key, _resume_chat(path, run_key, stream_lines, batch_list)

        def stream(batch_list, stream_lines, part=False, number=0, scope=None, prepared=None):
            nonlocal first_translation
            path, run_key, record = checkpoint_path, key, saved
            if scope is not None:
                path, run_key, restored_group = prepared or group_checkpoint(number, batch_list, stream_lines, scope)
                record, restored, restored_who = restored_group
                with lock:
                    results.update(restored)
                    who.update(restored_who)
                    finished[0] += len(restored)

            done, labels = {}, {}
            lessons = [] if history_mode() else None
            # A part of a long film reads from its own first line (and a source-only tail of the part before it); the
            # first line stays fixed for the whole part, so every request of the part shares one cached prefix.
            floor = batch_list[0][0] if part else None
            tail = part_tail_lines() if drafts else 0
            first = max(0, floor - (tail or SEGMENT_TAIL)) if part else None
            drafted = not (part and drafts and tail and number)
            for start, end in batch_list:
                with lock:
                    known = {i: results[i] for i in range(floor if part else history_from(start) if history_mode() else max(0, start - CONTEXT_BEFORE), end) if i in results}
                    labels.update({i: who[i] for i in known if i in who})
                if all(i in known for i in range(start, end)):
                    done.update(known)
                    continue
                with lock:
                    if first_translation is None:
                        first_translation = time.monotonic()
                if not drafted:
                    drafted = True
                    translated, speakers = draft_tail(stream_lines, floor, first)
                    done.update(translated)
                    labels.update(speakers)
                for i, vi in known.items():
                    done.setdefault(i, vi)
                local = {}
                translated, speakers = translate_batch(client, stream_lines, start, end, done, profile, system, labels,
                                                       local, lessons, first, dead_roles)
                with lock:
                    for name, value in local.items():
                        counts[name] = counts.get(name, 0) + value
                    results.update(translated)
                    who.update(speakers)
                    save_batch(path, run_key, client.model, record, stream_lines, start, end, translated, speakers)
                    finished[0] += end - start
                    progress(0.15 + 0.83 * finished[0] / len(lines), f"Đã dịch {finished[0]}/{len(lines)} đoạn thoại.")
                done.update(translated)
                labels.update(speakers)

        started = time.monotonic()
        pending = [b for b in batches if not all(i in results for i in range(*b))]
        if overlap:
            scopes = [vision_group_context(group, number, drafts, len(lines)) for number, group in enumerate(parts)]
            waiting_groups = {number: {span for span in batches if span[0] < hi and span[1] > lo}
                       for number, (lo, hi) in enumerate(scopes)}
            block_labels, futures, deferred = {}, [], []
            resume_groups = os.getenv("DUB_TRANSLATION_MODE") == "chat" and grouped
            if resume_groups and set(grouped) - {
                output.with_name(f"{output.name}.chat-checkpoint-group-{i+1}.json") for i in range(len(parts))
            }:
                raise ValueError("Checkpoint chat khác số nhóm. Giữ nguyên tệp, dừng dịch.")
            with ThreadPoolExecutor(max_workers=len(parts)) as pool:
                def on_block(span, found):
                    block_labels.update(found)
                    for number, needed in list(waiting_groups.items()):
                        needed.discard(span)
                        if needed:
                            continue
                        del waiting_groups[number]
                        lo, hi = scopes[number]
                        view, _, _ = vision_view(lines, {i: tag for i, tag in block_labels.items() if lo <= i < hi},
                                             dead_roles)
                        args = (parts[number], view, True, number, scopes[number])
                        if resume_groups:
                            prepared = group_checkpoint(number, parts[number], view, scopes[number])
                            deferred.append((*args, prepared))
                        else:
                            futures.append(pool.submit(stream, *args))

                run_vision(on_block)
                if waiting_groups:
                    raise CloudError("Vision chưa trả đủ khối cần cho lượt dịch theo nhóm.")
                futures.extend(pool.submit(stream, *args) for args in deferred)
                for future in futures:
                    future.result()
        elif pending:
            progress(0.15, f"Đang dịch {len(lines) - len(results)} đoạn thoại theo {len(batches)} khối.")
            # A film of 61 minutes has one part: translate it as before.
            streams = parts or plan_streams(batches, 1 if history_mode() else min(client.max_concurrent, PLAIN_STREAMS))
            if parts:
                progress(0.15, (f"Dịch song song {len(parts)} nhóm khối" if drafts else
                                f"Phim dài: dịch song song {len(parts)} phần") + ", mỗi nhóm có lịch sử riêng.")
            # Every part gets a thread; the client's request slots keep the requests in flight within the limit.
            with ThreadPoolExecutor(max_workers=len(streams)) as pool:
                for future in [pool.submit(stream, s, lines, bool(parts), n) for n, s in enumerate(streams)]:
                    future.result()
        completed = time.monotonic()
    if tail_log:
        write_json(output.with_name(output.name + ".part-tails.json"), {str(i): tail_log[i] for i in sorted(tail_log)})
    rows = [{**{k: v for k, v in line.items() if k not in ("budget", "seen", "seen_high", "reply_address")},
             "vi": (results[i] if line.get("confirmed_dialogue") else guard_unclear_dialogue(line, results[i])),
             **({"speaker_seen": line["seen"]} if line.get("seen") else {}),
             **({"speaker_guess": who[i]} if who.get(i) else {})} for i, line in enumerate(lines)]
    write_json(output, rows)
    if REVIEW_DIFFS:
        write_json(output.with_name(output.name + ".review-diffs.json"), sorted(REVIEW_DIFFS, key=lambda d: d["line"]))
    if counts.get("review_errors"):
        progress(0.99, f"Cảnh báo: {counts['review_errors']} khối không soát được vì lỗi API; bản dịch các khối đó chưa qua lượt soát.")
    write_json(output.with_name(output.name + ".cloud-stats.json"), {
        "model": client.model, "format": client.config["format"], "lines": len(lines), "batches": len(batches),
        "translate_seconds": round(completed - (first_translation or started), 1), "review": review_enabled(),
        "translation_mode": mode,
        "vision_overlap": overlap,
        "vision_translate_seconds": round(completed - pipeline_started, 1),
        "vision_seconds": round(vision_finished - pipeline_started, 1),
        "translation_started_seconds": (round(first_translation - pipeline_started, 1)
                                        if first_translation is not None else None),
        "reasoning": getattr(client, "reasoning", "none"), **counts, **vision_counts,
        **client.usage})
    progress(1.0, f"Đã lưu {len(rows)} đoạn dịch tiếng Việt.")
