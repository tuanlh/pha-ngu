# Research — RTX 5060 Ti 16 GB

- Media. NVIDIA documents the CUDA frame and NVENC path. Independent local smoke decoded and encoded 60 frames from the first two seconds at 5.69×. Transcode only once, then remux H.264 at export. Audio extraction and PCM mixing use CPU. [NVIDIA](https://docs.nvidia.com/video-technologies/video-codec-sdk/13.1/ffmpeg-with-nvidia-gpu/index.html)
- ASR. Select cached Faster-Whisper large-v3 CTranslate2 int8_float16 with timestamps and Mandarin selected. It avoids an uncached download and provides the accuracy-oriented baseline for a noisy film. Turbo has a smaller decoder and is an alternative if the actual baseline misses its time budget. [Faster-Whisper](https://github.com/SYSTRAN/faster-whisper)
- Translation. Select cached Tencent HY-MT2 7B CUDA Q8 as quality baseline. A smaller family member could improve latency at possible film terminology cost. Full GPU offload and bounded context must be verified. [Tencent HY-MT](https://github.com/Tencent-Hunyuan/Hy-MT)
- Voice. Select cached VieNeu v3 Turbo, a single preset voice and PyTorch CUDA. This avoids cloud/TTS charges and supports privacy. Compare voice output to source time slots and check words manually. [VieNeu](https://docs.vieneu.io/docs/sdk/standard-mode/)
- Run inference stages serially to bound VRAM. Keep audio and videos offline. Take an observed baseline on the authorized clip before claiming performance or quality. Where separation is unavailable, attenuate the original chiefly during speech and evaluate residual Mandarin and music on the resulting clip.

- Separation. Use cached BS-RoFormer weights and a CUDA stereo vocal extraction stage. A per-window overlap-add keeps GPU work bounded. Validate matching sample count and listen for bleed. [BS-RoFormer paper](https://arxiv.org/abs/2309.02612)

## Căn chỉnh thoại trên đoạn mẫu

Lượt đầu dùng timestamp từ nhưng cho vài mảnh câu kéo dài 12–30 giây. Thử cắt bằng VAD cải thiện mốc ở 01:05 song bỏ một số câu nhỏ giữa tiếng nền. Các cửa sổ 15 giây chồng lấn giữ đồng hồ gốc, khôi phục các mốc quanh 01:03, 01:32, 02:00 và 02:25 trong thử nghiệm. Vì Whisper có thể sinh lời quảng bá giả, chỉ cửa sổ có dấu hiệu đặc trưng mới được nhận dạng lại bằng VAD. Kết luận dựa trên ba phút đã duyệt để thử và các phụ đề đóng sẵn ở những khung hình kiểm tra.

Đối chiếu phụ đề cũng phát hiện một số từ đồng âm về cách gọi người thân, thành ngữ và gánh nước. Bước dịch sửa những trường hợp có đủ dấu hiệu ngữ cảnh, giữ zh gốc và ghi zh_corrected để QA đối chiếu.
