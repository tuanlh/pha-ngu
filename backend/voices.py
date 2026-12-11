"""App voice IDs and their canonical VieNeu preset names. The narration uses one voice for every line."""

import os

from common import ROOT, read_json


VOICE_ASSETS = ROOT / "assets" / "voices"
# Hải Đăng, chosen by the owner after listening to long samples of all 25 voices (Đức Trí, picked first, read too
# slowly: 47% of the lines needed more than 1.25x speed-up). Keep it in step with `default_voice` in src/lib.rs.
DEFAULT_VOICE_ID = "hai-dang"


def voice_catalog():
    return read_json(VOICE_ASSETS / "catalog.json")


def find_voice(voice_id):
    for voice in voice_catalog():
        if voice["id"] == voice_id:
            return voice
    raise ValueError(f"Không có giọng thuyết minh với mã '{voice_id}'. Chọn một giọng trong danh mục.")


def selected_voice():
    return find_voice(os.environ.get("DUB_VOICE_ID") or DEFAULT_VOICE_ID)
