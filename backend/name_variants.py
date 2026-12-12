"""One spelling for one recurring place, item or sect name across a whole film.

Dubbed Chinese series often carry burned-in subtitles that were themselves made by speech recognition, so the
on-screen text and the audio can agree on the same wrong spelling (安城县, 安平县, 安阳县 for one county that
the story also calls 安昌县). The OCR-versus-ASR repair in `ocr_repair` has nothing to compare there, so the
translator used to see several names and wrote several Vietnamese names.

This module starts from the names the Film Bible already knows (so the boundaries of a name are known) and looks
for strings in the film that differ from one of them by exactly one character. It does two things:

* `find_clusters` lists every such group with the evidence per spelling (lines on screen, lines heard, lines
  where screen and audio disagree, the Bible meaning, a few context lines). The cloud review step in
  `cloud_translate.review_names` reads these clusters and decides which spellings are one name.
* `find_variants` / `consolidate` apply a deterministic rule on the same evidence and are the fallback when the
  review is off or fails: a variant is joined when it is rare, the Bible calls it a variant, or screen and audio
  disagree between the two spellings in at least two lines. The canonical spelling is the one the text and the
  audio together show most often among the Bible's own names.

Nothing is hard-coded: the evidence is the film's own lines.
"""
from collections import Counter, defaultdict
import re

import vietphrase

HAN = re.compile(r"[㐀-䶿一-鿿豈-﫿]")
# Closed list of suffixes that make a short Han string a named place, item, sect or title (persons are not touched).
NAME_SUFFIXES = frozenset("县镇郡州村山河城府国门宗派堂丸丹草石剑阵洞岛谷关寨庄岭湖海洲峰宫殿楼阁界域")
MIN_LENGTH, MAX_LENGTH = 3, 5
# The canonical spelling must be shown or heard this many times in the film.
MIN_CANONICAL = 6
# A variant is joined when it is shown in at most RARE_LINES lines, when the Bible calls it a variant, or when
# screen and audio disagree between the two spellings in MIN_CONTRADICTIONS lines.
RARE_LINES = 2
MIN_CONTRADICTIONS = 2
CONTEXT_LINES = 5
MAX_CLUSTER = 8
BIBLE_VARIANT = re.compile(r"\b(?:variant|alias|misheard|mis-?heard|same (?:as|place|name)|also called|another name|"
                           r"alternate|alternative)\b", re.IGNORECASE)


def _han(text):
    return "".join(HAN.findall(text or ""))


def _wildcards(name):
    """Regexes matching the strings that differ from `name` in exactly one non-initial, non-final character."""
    return [re.compile(re.escape(name[:k]) + "(?!" + re.escape(name[k]) + ")" + HAN.pattern + re.escape(name[k + 1:]))
            for k in range(1, len(name) - 1)]


def known_names(bible):
    """{zh: meaning} for the Bible entries that are named places, items or sects."""
    known = {}
    for item in (bible or {}).get("glossary") or []:
        zh = _han(str(item.get("zh", "")))
        if MIN_LENGTH <= len(zh) <= MAX_LENGTH and zh[-1] in NAME_SUFFIXES:
            known[zh] = str(item.get("meaning", ""))
    return known


def _inside_word(variant, name):
    """True when the character that differs from `name` forms a dictionary word with a neighbour (还有 in 还有丹)."""
    k = next(index for index in range(len(name)) if name[index] != variant[index])
    for start in (k - 1, k):
        if start >= 0 and start + 2 <= len(variant) - 1 and vietphrase.lookup(variant[start:start + 2]):
            return True
    return False


class _Disjoint:
    def __init__(self):
        self.parent = {}

    def find(self, x):
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a, b):
        self.parent[self.find(a)] = self.find(b)


def _evidence(lines, text_of, known):
    """(screen texts, audio texts, shown, heard, contradicted, edges): every one-character neighbour of a known name."""
    screen = [_han(text_of(line)) for line in lines]
    audio = [_han(" ".join(line.get("subtitle_asr") or [])) for line in lines]
    shown, heard, contradicted = Counter(), Counter(), Counter()
    edges = []
    for name in known:
        regexes = _wildcards(name)
        shown[name] += sum(1 for text in screen if name in text)
        heard[name] += sum(1 for text in audio if name in text)
        near = Counter()
        for text, sound in zip(screen, audio):
            for regex in regexes:
                for match in set(regex.findall(text)):
                    near[match] += 1
                    if match not in sound and name in sound:
                        contradicted[frozenset((name, match))] += 1
                for match in set(regex.findall(sound)):
                    heard[match] += 1
                    if match not in text and name in text:
                        contradicted[frozenset((name, match))] += 1
        edges += [(name, variant) for variant in near]
    for _, variant in edges:
        if not shown[variant]:
            shown[variant] = sum(1 for text in screen if variant in text)
    return screen, audio, shown, heard, contradicted, edges


def find_variants(lines, text_of, known):
    """{variant: canonical} by the deterministic rule: names of this film that are one spelling written several ways."""
    screen, audio, shown, heard, contradicted, edges = _evidence(lines, text_of, known)
    groups = _Disjoint()
    claimed = defaultdict(set)
    for name, variant in edges:
        clash = contradicted[frozenset((name, variant))]
        if variant in known:
            ok = clash >= MIN_CONTRADICTIONS or bool(BIBLE_VARIANT.search(known[variant]))
        else:
            # A rare string is a misspelling, not a real word of the film: the audio must hear the canonical name
            # in that line, or the changed character must not belong to a dictionary word (还有丹: 还有).
            ok = clash >= MIN_CONTRADICTIONS or (
                shown[variant] <= RARE_LINES and (clash >= 1 or not _inside_word(variant, name)))
        if ok:
            claimed[variant].add(name)
    for variant, names in claimed.items():
        # A string that is one character from two different known names is ambiguous: leave it alone.
        if variant not in known and len(names) > 1:
            continue
        for name in names:
            groups.union(variant, name)
    clusters = defaultdict(set)
    for member in {m for pair in claimed.items() for m in (pair[0], *pair[1])}:
        clusters[groups.find(member)].add(member)
    score = {name: shown[name] + heard[name] for name in set(shown) | set(heard) | set(known)}
    result = {}
    for members in clusters.values():
        canon_pool = [m for m in members if m in known] or list(members)
        canonical = max(canon_pool, key=lambda m: (score.get(m, 0), shown[m], m))
        if score.get(canonical, 0) < MIN_CANONICAL:
            continue
        # One line that carries two spellings of the cluster names two different things: leave the cluster.
        if any(sum(member in text for member in members) > 1 for text in screen):
            continue
        for member in members:
            if member != canonical:
                result[member] = canonical
    return result


def _contexts(member, screen, audio, lines):
    """Up to CONTEXT_LINES places that show the spelling, spread over the film: the line (what the screen wrote, and
    what the audio heard when it differs) with the line before it, so the model sees who is talking about what."""
    hits = [i for i, text in enumerate(screen) if member in text] or [i for i, text in enumerate(audio) if member in text]
    if len(hits) > CONTEXT_LINES:
        hits = [hits[round(k * (len(hits) - 1) / (CONTEXT_LINES - 1))] for k in range(CONTEXT_LINES)]

    def say(i):
        text = (lines[i].get("zh_corrected") or lines[i].get("zh_punctuated") or lines[i].get("zh") or "").strip()
        heard = " ".join(lines[i].get("subtitle_asr") or []).strip()
        return text if not heard or _han(heard) == _han(text) else f"{text} (ASR: {heard})"

    return [(f"{say(i - 1)} / " if i else "") + say(i) for i in dict.fromkeys(hits)]


def find_clusters(lines, text_of, known, series=None):
    """Every group of spellings one character apart, with the evidence per spelling, for the review step.

    `series` is {zh: entry} from the series store: a name settled in an earlier film joins the group even when
    this film never writes it, so the review can see that this film's 安城县 is the series' 安昌县.

    [{"members": [{"zh", "screen", "heard", "in_bible", "meaning", "series", "contexts"}],
      "same_line_disagreements": [[a, b, lines where one writes a and the other b]],
      "default": canonical or "", "rule": {variant: canonical}}]
    `rule` is what the counting rule alone would merge in this group (empty when it would leave the group alone)."""
    series = {zh: entry for zh, entry in (series or {}).items()
              if MIN_LENGTH <= len(_han(zh)) <= MAX_LENGTH and _han(zh)[-1] in NAME_SUFFIXES and entry.get("vi")}
    everything = {**{zh: "" for zh in series}, **known}
    screen, audio, shown, heard, contradicted, edges = _evidence(lines, text_of, everything)
    seen = lambda m: shown[m] + heard[m] > 0 or m in series  # noqa: E731
    groups = _Disjoint()
    for name, variant in edges:
        if seen(variant) and not (variant not in everything and _inside_word(variant, name) and shown[variant] > RARE_LINES):
            groups.union(name, variant)
    members_of = defaultdict(set)
    for name, variant in edges:
        for member in (name, variant):
            if seen(member):
                members_of[groups.find(member)].add(member)
    rule = find_variants(lines, text_of, known)
    clusters = []
    for members in members_of.values():
        if len(members) < 2:
            continue
        ordered = sorted(members, key=lambda m: (-(shown[m] + heard[m]), m))[:MAX_CLUSTER]
        if sum(shown[m] + heard[m] for m in ordered) < MIN_CANONICAL:
            continue
        default = next((rule[m] for m in ordered if m in rule), "")
        pairs = sorted(([a, b, contradicted[frozenset((a, b))]] for a in ordered for b in ordered
                        if a < b and contradicted[frozenset((a, b))]), key=lambda pair: -pair[2])
        clusters.append({
            "same_line_disagreements": pairs,
            "members": [{"zh": m, "screen": shown[m], "heard": heard[m], "in_bible": m in known,
                         "meaning": known.get(m, ""), "series": (series.get(m) or {}).get("vi", ""),
                         "series_source": (series.get(m) or {}).get("source", ""),
                         "contexts": _contexts(m, screen, audio, lines)} for m in ordered],
            "default": default,
            "rule": {m: rule[m] for m in ordered if m in rule},
        })
    clusters.sort(key=lambda c: -sum(m["screen"] + m["heard"] for m in c["members"]))
    return clusters


def apply_mapping(lines, variants, text_of=None):
    """Rewrite each variant spelling to its canonical one in `zh_corrected`; the change is recorded per line in
    `name_variant_repairs`."""
    text_of = text_of or (lambda line: line.get("zh_corrected") or line.get("zh_punctuated") or line.get("zh") or "")
    if not variants:
        return lines
    ordered = sorted(variants, key=len, reverse=True)
    result = []
    for line in lines:
        text = text_of(line)
        fixed, done = text, []
        for variant in ordered:
            if variant in fixed:
                fixed = fixed.replace(variant, variants[variant])
                done.append([variant, variants[variant]])
        result.append({**line, "zh_corrected": fixed, "name_variant_repairs": done} if fixed != text else line)
    return result


def consolidate(lines, bible, text_of=None):
    """The deterministic pass alone. Returns (lines, {variant: canonical})."""
    text_of = text_of or (lambda line: line.get("zh_corrected") or line.get("zh_punctuated") or line.get("zh") or "")
    variants = find_variants(lines, text_of, known_names(bible))
    return apply_mapping(lines, variants, text_of), variants
