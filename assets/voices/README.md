# Mẫu giọng thuyết minh

Hai mươi lăm tệp WAV trong thư mục này do VieNeu-TTS v3 Turbo tổng hợp trên GPU từ cùng một câu mẫu gốc. Tên trong danh mục dùng tên chính thức của preset trong SDK VieNeu 3.8.5. VieNeu công bố điều khoản sử dụng các preset và đoạn âm thanh tổng hợp trên thẻ mô hình. [VieNeu-TTS v3 Turbo](https://huggingface.co/pnnbao-ump/VieNeu-TTS-v3-Turbo)

Để tạo lại các mẫu sau khi cài runtime, chạy từ thư mục gốc dự án.

```powershell
.\.venv\Scripts\python.exe -B .\backend\generate_voice_samples.py
```
