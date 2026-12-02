"""App voice IDs and their canonical VieNeu preset names."""

import os

from common import ROOT, read_json


VOICE_ASSETS = ROOT / "assets" / "voices"
DEFAULT_VOICE_ID = "hai-dang"


def voice_catalog():
    return read_json(VOICE_ASSETS / "catalog.json")


def selected_voice():
    voice_id = os.environ.get("DUB_VOICE_ID", DEFAULT_VOICE_ID)
    for voice in voice_catalog():
        if voice["id"] == voice_id:
            return voice
    raise ValueError(f"Không có giọng thuyết minh với mã '{voice_id}'. Chọn một giọng trong danh mục.")
