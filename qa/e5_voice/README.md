# E5: tín hiệu giọng nói cho nhãn người nói (chỉ đo, chưa nối vào app)

Chạy từ thư mục này, trong một venv riêng (torch cu128, `modelscope`, `funasr`, `pyannote.audio` 4.2, `scikit-learn`, `hdbscan`, `soundfile`), với `audio/<job>.wav` là `vocals.wav` đã đổi sang 16 kHz mono và cắt 30 phút đầu, `out/` là kết quả. Đường dẫn job nằm trong `jobs.py` (thư mục `work/` của máy Tuan). Kết quả và cách đọc: `specs/001-dubbing-preview/research.md` mục "E5" và `qa.md` mục "E5".

`pyannote_diar.py` (pyannote community-1), `camplus_diar.py` (pipeline 3D-Speaker, đã loại), `embed_lines.py` (CAM++ theo từng dòng), `pairs.py` (độ giống giọng giữa hai dòng liền nhau), `make_pair_sheets.py` (bảng chấm mù, khóa đáp án ở thư mục khác), `disagree.py`/`analyze.py`/`line_cluster.py`/`centroid.py` (các cách gán tên theo cụm đã thử).

T091/T092: `make_hints.py` (chỗ đổi giọng cho `DUB_CLOUD_VOICE_HINTS`), `make_voice_ids.py` (vector giọng cho `DUB_CLOUD_VOICE_IDS`), `replay_review.py` (chỉ chạy lại lượt soát), `draft_probe.py` (gửi request dịch nháp của khối 1 nhiều lần, giữ phần suy luận; `probe_rules/` là các quy tắc đã thử), `speaker_probe.py` (hỏi riêng ai nói), `score_listen.py` (chấm theo 40 đáp án nghe). `draft_probe.py` và `speaker_probe.py` chạy từ gốc repo bằng `.venv` của app.
`run_job.sh` dịch một job vào `work/e5-diarization/runs/` có hoặc không có mã giọng; `make_compare_page.py` dựng trang nghe so hai kiểu (dùng chung trang của `make_listen_page.py`).
`score_compare.py` chấm đáp án nghe của phim thứ hai và quét ngưỡng cụm giọng trên cả hai phim đã nghe.
`embed_lines_wespeaker.py`, `compare_embeddings.py`, `worker_distance.py` và `score_wespeaker.py` dùng để thử mô hình giọng khác (wespeaker).
