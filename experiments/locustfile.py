"""Load test EcoSort dengan Locust: pengguna virtual mengunggah foto ke /api/classify.

Dijalankan oleh run_experiment.sh, tetapi bisa juga langsung:
    locust -f experiments/locustfile.py --headless -u 20 -r 5 -t 60s \
           --host http://localhost:8080 --csv experiments/results/uji

Variabel lingkungan:
    IMG_SET      kecil | besar | campur   (default campur)
    LARGE_RATIO  porsi gambar besar pada mode campur (default 0.3)
    IMG_DIR      folder gambar (default experiments/sample_images)
    WAIT_MIN / WAIT_MAX  jeda antar request tiap pengguna, detik (default 0.5 / 1.5)
"""
import glob
import os
import random

from locust import HttpUser, between, task

IMG_DIR = os.getenv("IMG_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_images"))
IMG_SET = os.getenv("IMG_SET", "campur")
LARGE_RATIO = float(os.getenv("LARGE_RATIO", "0.3"))
WAIT_MIN = float(os.getenv("WAIT_MIN", "0.5"))
WAIT_MAX = float(os.getenv("WAIT_MAX", "1.5"))


def muat(awalan):
    """Baca semua gambar berawalan tertentu ke memori: (nama, isi, content-type)."""
    hasil = []
    for path in sorted(glob.glob(os.path.join(IMG_DIR, awalan + "*"))):
        ext = os.path.splitext(path)[1].lower()
        tipe = "image/png" if ext == ".png" else "image/jpeg"
        with open(path, "rb") as f:
            hasil.append((os.path.basename(path), f.read(), tipe))
    return hasil


KECIL = muat("kecil_")
BESAR = muat("besar_")
if not (KECIL or BESAR):
    raise SystemExit(f"Tidak ada gambar uji di {IMG_DIR}. Jalankan dulu: python3 experiments/make_test_images.py")


def pilih_gambar():
    if IMG_SET == "kecil" and KECIL:
        return random.choice(KECIL)
    if IMG_SET == "besar" and BESAR:
        return random.choice(BESAR)
    if BESAR and KECIL:
        return random.choice(BESAR if random.random() < LARGE_RATIO else KECIL)
    return random.choice(BESAR or KECIL)


class PenggunaEcoSort(HttpUser):
    wait_time = between(WAIT_MIN, WAIT_MAX)

    @task
    def klasifikasi(self):
        nama, isi, tipe = pilih_gambar()
        with self.client.post(
            "/api/classify",
            files={"file": (nama, isi, tipe)},
            name="/api/classify",
            catch_response=True,
        ) as r:
            if r.status_code == 200:
                r.success()
            else:
                r.failure(f"HTTP {r.status_code}")
