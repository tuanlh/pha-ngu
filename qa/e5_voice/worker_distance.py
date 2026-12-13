"""backend/worker.py with another VOICE_DISTANCE, to measure a different voice embedding (T092) without changing the app.

    QA_VOICE_DISTANCE=0.65 python worker_distance.py <backend folder> translate --input ... --output ...
"""
import os, runpy, sys

backend = sys.argv.pop(1)
sys.path.insert(0, backend)
import cloud_translate

cloud_translate.VOICE_DISTANCE = float(os.environ['QA_VOICE_DISTANCE'])
print('voice distance', cloud_translate.VOICE_DISTANCE, file=sys.stderr, flush=True)
runpy.run_path(os.path.join(backend, 'worker.py'), run_name='__main__')
