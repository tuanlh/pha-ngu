# E5: tín hiệu giọng nói cho nhãn người nói (chỉ đo, chưa nối vào app)

Chạy từ thư mục này, trong một venv riêng (torch cu128, `modelscope`, `funasr`, `pyannote.audio` 4.2, `scikit-learn`, `hdbscan`, `soundfile`), với `audio/<job>.wav` là `vocals.wav` đã đổi sang 16 kHz mono và cắt 30 phút đầu, `out/` là kết quả. Đường dẫn job nằm trong `jobs.py` (thư mục `work/` của máy Tuan). Kết quả và cách đọc: `specs/001-dubbing-preview/research.md` mục "E5" và `qa.md` mục "E5".

`pyannote_diar.py` (pyannote community-1), `camplus_diar.py` (pipeline 3D-Speaker, đã loại), `embed_lines.py` (CAM++ theo từng dòng), `pairs.py` (độ giống giọng giữa hai dòng liền nhau), `make_pair_sheets.py` (bảng chấm mù, khóa đáp án ở thư mục khác), `disagree.py`/`analyze.py`/`line_cluster.py`/`centroid.py` (các cách gán tên theo cụm đã thử).
