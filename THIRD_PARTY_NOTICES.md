# Thông báo về thành phần của bên thứ ba

Phá Ngữ là phần mềm tự do theo GNU GPL v3 (xem `LICENSE`). Bản cài đặt kèm hoặc tải về các thành phần sau, mỗi thành phần theo giấy phép của chính nó.

## Kèm trong bộ cài

| Thành phần | Giấy phép | Nguồn |
|---|---|---|
| FFmpeg và FFprobe (bản "full" của gyan.dev, biên dịch với `--enable-gpl --enable-version3`, NVENC, CUDA) | GPL v3 | https://www.gyan.dev/ffmpeg/builds/ , mã nguồn: https://ffmpeg.org/download.html |
| uv (quản lý Python và gói) | MIT hoặc Apache-2.0 | https://github.com/astral-sh/uv |
| Microsoft Visual C++ Runtime x64 (`vcruntime140.dll`) | Điều khoản phân phối lại Microsoft Visual Studio | https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files |
| Từ điển Hán-Việt `backend/data/hanviet.json` (hanviet-pinyin-wordlist) | MIT, xem `backend/data/hanviet.LICENSE` | https://github.com/ph0ngp/hanviet-pinyin-wordlist |
| Từ điển VietPhrase `backend/data/vietphrase.json.gz`, dựng từ dữ liệu cộng đồng | Nguồn gốc không nêu giấy phép; xem `backend/data/vietphrase.SOURCE.md` | https://github.com/truyencuatui/VietPhrase |
| Mẫu giọng `assets/voices/*.wav`, sinh bằng VieNeu-TTS-v3-Turbo | Apache-2.0 (theo model) | https://huggingface.co/pnnbao-ump/VieNeu-TTS-v3-Turbo |
| Thư viện Rust (eframe/egui, rusqlite, serde, windows-sys...) | MIT hoặc Apache-2.0 (xem từng crate trong `Cargo.lock`) | https://crates.io |

## Tải về ở lần chạy đầu (không nằm trong bộ cài)

Các model tải thẳng từ nơi phát hành gốc, đúng phiên bản đã ghim trong `backend/common.py`:

| Model | Giấy phép (theo trang Hugging Face, đã kiểm 2026-12-09) |
|---|---|
| `Qwen/Qwen3-ASR-1.7B`, `Qwen/Qwen3-ForcedAligner-0.6B` | Apache-2.0 |
| `pnnbao-ump/VieNeu-TTS-v3-Turbo` | Apache-2.0 |
| `OpenMOSS-Team/MOSS-Audio-Tokenizer-Nano` | Apache-2.0 |
| `prithivMLmods/Common-Voice-Gender-Detection` (nền `facebook/wav2vec2-base-960h`) | Apache-2.0 |
| `PaddlePaddle/PP-OCRv5_server_det_onnx`, `PP-OCRv5_server_rec_onnx`, `PP-OCRv6_small_rec_onnx` | Apache-2.0 |
| `model_bs_roformer_ep_317_sdr_12.9755.ckpt` (tách thoại, tải bằng `audio-separator`) | Chưa xác nhận được giấy phép của trọng số; không phân phối lại trong bộ cài |

PyTorch (BSD-3-Clause), `transformers`, `onnxruntime`, `audio-separator`, `qwen-asr`, `vieneu` và các gói Python khác trong `backend/requirements*.txt` được cài từ PyPI và PyTorch với giấy phép của từng gói.

Phần dịch gửi lời thoại dạng văn bản tới API LLM do người dùng cấu hình; điều khoản dùng API do nhà cung cấp đó quy định.
