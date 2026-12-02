"""Generate the bundled examples offline with the pinned CUDA VieNeu model."""

import os

from common import atomic_replace, require_cuda
from tts import load_model
from voices import VOICE_ASSETS, voice_catalog


TEXT = "Gió lùa qua mặt nước. Chàng khẽ nhấc chiếc hồ lô, rồi nghe một tiếng động phía sau."


def main():
    import numpy as np
    import soundfile

    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    torch = require_cuda()
    model = load_model(batch_size=1)
    print(f"GPU: {torch.cuda.get_device_name()}", flush=True)
    for preset in voice_catalog():
        voice = model.get_preset_voice(preset["name"])
        torch.manual_seed(2026)
        (samples,) = model.infer_batch([TEXT], voice=voice, batch_size=1)
        if not np.isfinite(samples).all() or not 2 <= len(samples) / model.sample_rate <= 12:
            raise RuntimeError(f"Invalid sample for {preset['name']}")
        path = VOICE_ASSETS / preset["sample"]
        temporary = path.with_name(path.name + ".tmp")
        soundfile.write(temporary, samples, model.sample_rate, subtype="PCM_16", format="WAV")
        atomic_replace(temporary, path)
        print(f"{preset['id']} {len(samples) / model.sample_rate:.2f}s", flush=True)


if __name__ == "__main__":
    main()
