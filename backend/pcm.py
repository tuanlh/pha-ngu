"""Bounded, seekable PCM reads on the original or a resampled frame clock."""

from math import gcd
from threading import Lock


def wav_format(frames, channels, sample_bytes):
    # Leave room for RIFF metadata and padding below the unsigned 32-bit size limit.
    return "RF64" if frames * channels * sample_bytes >= (1 << 32) - 65536 else "WAV"


class PcmAudio:
    def __init__(self, stream, rate, mono=False):
        self.stream = stream
        self.mono = mono
        factor = gcd(stream.samplerate, rate)
        self.up = rate // factor
        self.down = stream.samplerate // factor
        self.frames = (stream.frames * self.up + self.down - 1) // self.down
        self.lock = Lock()

    def __len__(self):
        return self.frames

    def __getitem__(self, key):
        start, end, step = key.indices(self.frames)
        if step != 1:
            raise ValueError("PCM windows must be contiguous.")
        if end <= start:
            return self._read_source(0, 0)
        if self.up == self.down:
            return self._read_source(start, end)

        from scipy.signal import resample_poly

        # SciPy's default FIR half-length is 10 * max(up, down) at the upsampled
        # rate. Add context on both sides and align the read origin to the phase
        # grid, so cropping yields the same samples as resampling the entire file.
        margin = (10 * max(self.up, self.down) + self.up - 1) // self.up + 2
        first = start * self.down // self.up - margin
        first = max(0, first // self.down * self.down)
        last = min(self.stream.frames, (end * self.down + self.up - 1) // self.up + margin)
        samples = self._read_source(first, last)
        block = resample_poly(samples, self.up, self.down, axis=0)
        offset = start - first * self.up // self.down
        return block[offset:offset + end - start]

    def _read_source(self, start, end):
        with self.lock:
            self.stream.seek(start)
            samples = self.stream.read(end - start, dtype="float32", always_2d=True)
        return samples.mean(axis=1) if self.mono else samples
