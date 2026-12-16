"""Membuat gambar uji sintetis untuk load test dan profiling.

  kecil_XX.jpg : 640x480   (seperti foto biasa)
  besar_XX.jpg : 4000x3000 (12 MP, seperti foto kamera ponsel) -> dipakai skenario memori

Gambar dibuat dari pola halus ditambah sedikit noise, supaya ukuran filenya wajar
(di bawah batas unggah 10 MB milik backend). Foto sampah asli boleh ditaruh di
folder yang sama dengan awalan kecil_ atau besar_; locustfile.py ikut memakainya.

Pemakaian (dari root repo):
    python3 experiments/make_test_images.py
    python3 experiments/make_test_images.py --kecil 10 --besar 10
"""
import argparse
import os

import numpy as np
from PIL import Image

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_images")


def buat_gambar(rng, lebar, tinggi, noise):
    # Pola acak beresolusi rendah, diperbesar dengan halus
    dasar = rng.integers(0, 255, (24, 32, 3), dtype=np.uint8)
    img = Image.fromarray(dasar).resize((lebar, tinggi), Image.BICUBIC)
    arr = np.asarray(img, dtype=np.int16)
    arr += rng.integers(-noise, noise + 1, arr.shape, dtype=np.int16)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--kecil", type=int, default=5, help="jumlah gambar kecil (default 5)")
    ap.add_argument("--besar", type=int, default=5, help="jumlah gambar besar (default 5)")
    ap.add_argument("--out", default=FOLDER, help="folder tujuan")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    rng = np.random.default_rng(42)

    for awalan, jumlah, (w, h), noise in (
        ("kecil", args.kecil, (640, 480), 8),
        ("besar", args.besar, (4000, 3000), 6),
    ):
        for i in range(1, jumlah + 1):
            path = os.path.join(args.out, f"{awalan}_{i:02d}.jpg")
            buat_gambar(rng, w, h, noise).save(path, quality=85)
            print(f"{path}  {os.path.getsize(path) / 1024 / 1024:.2f} MB")


if __name__ == "__main__":
    main()
