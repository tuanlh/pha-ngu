"""App voice IDs and their canonical VieNeu preset names. The narration uses one voice for every line."""

import os

from common import ROOT, read_json


VOICE_ASSETS = ROOT / "assets" / "voices"
# Đức Trí: a deep, warm male preset (median pitch 109 Hz, strong low end), chosen by the owner after listening to
# Thiền Tâm Đức, Đức Trí and Adam. Keep it in step with `default_voice` in src/lib.rs.
DEFAULT_VOICE_ID = "duc-tri"


def voice_catalog():
    return read_json(VOICE_ASSETS / "catalog.json")


def find_voice(voice_id):
    for voice in voice_catalog():
        if voice["id"] == voice_id:
            return voice
    raise ValueError(f"Không có giọng thuyết minh với mã '{voice_id}'. Chọn một giọng trong danh mục.")


def selected_voice():
    return find_voice(os.environ.get("DUB_VOICE_ID") or DEFAULT_VOICE_ID)
