"""Cheap structural lint for translation.json: tokens that are not Vietnamese syllables, Chinese left over, empty or
repeated lines, very long lines, odd punctuation. A reading aid for the post-check; it never edits anything."""
import collections, json, re, sys, unicodedata
V = "aàáảãạăằắẳẵặâầấẩẫậeèéẻẽẹêềếểễệiìíỉĩịoòóỏõọôồốổỗộơờớởỡợuùúủũụưừứửữựyỳýỷỹỵ"
SYLLABLE = re.compile(rf"^(ngh|ng|nh|ch|gh|gi|kh|ph|qu|th|tr|[bcdđghklmnpqrstvx])?[{V}]+(ch|ng|nh|[cmnpt])?$", re.I)
CJK = re.compile(r"[㐀-鿿]")
def tokens(text):
    return re.findall(r"[^\W\d_]+", unicodedata.normalize("NFC", text))
def main(path):
    rows = json.load(open(path, encoding="utf-8"))
    out = collections.defaultdict(list)
    seen = collections.Counter()
    for i, row in enumerate(rows):
        vi = (row.get("vi") or "").strip()
        if not vi: out["empty"].append((i, row.get("zh"), vi)); continue
        if CJK.search(vi): out["cjk"].append((i, row.get("zh"), vi))
        odd = [t for t in tokens(vi) if not SYLLABLE.match(t)]
        if odd: out["non-vietnamese token"].append((i, odd, vi))
        if len(vi) > 160: out["long"].append((i, len(vi), vi))
        if re.search(r"([,.!?])\1{2,}|\s{2,}|\(.*\)|\[.*\]|[*_#]", vi): out["punctuation/markup"].append((i, vi))
        seen[vi] += 1
    for vi, count in seen.items():
        if count >= 4 and len(vi) > 12: out["repeated"].append((count, vi))
    print(path, len(rows), "lines")
    for kind, items in out.items():
        print(f"- {kind}: {len(items)}")
        for item in items[:12]: print("   ", item)
if __name__ == "__main__":
    main(sys.argv[1])
