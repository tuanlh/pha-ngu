"""App voice IDs and their canonical VieNeu preset names."""

import os

from common import ROOT, read_json


VOICE_ASSETS = ROOT / "assets" / "voices"
DEFAULT_MALE_VOICE_ID = "hai-dang"
DEFAULT_FEMALE_VOICE_ID = "truc-ly"
DEFAULT_VOICE_ID = DEFAULT_MALE_VOICE_ID


def voice_catalog():
    return read_json(VOICE_ASSETS / "catalog.json")


def find_voice(voice_id):
    for voice in voice_catalog():
        if voice["id"] == voice_id:
            return voice
    raise ValueError(f"Không có giọng thuyết minh với mã '{voice_id}'. Chọn một giọng trong danh mục.")


def selected_voice():
    return find_voice(os.environ.get("DUB_VOICE_ID", DEFAULT_VOICE_ID))


def selected_voices():
    male_env = os.environ.get("DUB_MALE_VOICE_ID")
    legacy_env = os.environ.get("DUB_VOICE_ID")
    female_env = os.environ.get("DUB_FEMALE_VOICE_ID")

    if male_env:
        male = find_voice(male_env)
        if male.get("gender") != "male":
            raise ValueError(f"Giọng '{male_env}' không phải giọng nam.")
    elif legacy_env:
        male = find_voice(legacy_env)
    else:
        male = find_voice(DEFAULT_MALE_VOICE_ID)

    female_id = female_env or DEFAULT_FEMALE_VOICE_ID
    female = find_voice(female_id)
    if female.get("gender") != "female":
        raise ValueError(f"Giọng '{female_id}' không phải giọng nữ.")

    return {"male": male, "female": female}
