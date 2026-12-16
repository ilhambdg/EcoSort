"""Versioning data: membuat manifest dataset (hash tiap file + hash keseluruhan).

Dataset TrashNet tidak disimpan di Git (ukurannya besar). Sebagai gantinya, manifest ini
dicatat di repository. Kalau satu file dataset berubah, hash keseluruhan ikut berubah, jadi
setiap model bisa ditelusuri ke versi data yang dipakainya. (Ini pengganti ringan DVC,
sesuai rencana di proposal.)

Pemakaian (dari root repo):
    python3 mlops/dataset_manifest.py --data-dir /path/ke/dataset-resized

Struktur folder yang diharapkan (satu subfolder per kelas):
    dataset-resized/cardboard/*.jpg, glass/*.jpg, metal/*.jpg, paper/*.jpg, plastic/*.jpg, trash/*.jpg

Keluaran: mlops/dataset_manifest.json
"""
import argparse
import datetime
import hashlib
import json
import os

EKSTENSI = {".jpg", ".jpeg", ".png", ".bmp"}


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blok in iter(lambda: f.read(1024 * 1024), b""):
            h.update(blok)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--data-dir", required=True, help="folder dataset (berisi subfolder per kelas)")
    ap.add_argument("--out", default="mlops/dataset_manifest.json", help="berkas keluaran")
    ap.add_argument("--nama", default="TrashNet (dataset-resized)", help="nama dataset")
    args = ap.parse_args()

    if not os.path.isdir(args.data_dir):
        raise SystemExit(f"Folder tidak ditemukan: {args.data_dir}")

    files = []
    kelas = {}
    for nama_kelas in sorted(os.listdir(args.data_dir)):
        folder = os.path.join(args.data_dir, nama_kelas)
        if not os.path.isdir(folder):
            continue
        for nama in sorted(os.listdir(folder)):
            if os.path.splitext(nama)[1].lower() not in EKSTENSI:
                continue
            path = os.path.join(folder, nama)
            files.append({
                "path": f"{nama_kelas}/{nama}",
                "sha256": sha256_file(path),
                "bytes": os.path.getsize(path),
            })
            kelas[nama_kelas] = kelas.get(nama_kelas, 0) + 1

    if not files:
        raise SystemExit("Tidak ada gambar ditemukan. Pastikan --data-dir berisi subfolder per kelas.")

    gabungan = "\n".join(f"{f['path']}:{f['sha256']}" for f in files)
    manifest = {
        "dataset": args.nama,
        "dibuat_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "jumlah_file": len(files),
        "jumlah_per_kelas": kelas,
        "dataset_sha256": hashlib.sha256(gabungan.encode("utf-8")).hexdigest(),
        "files": files,
    }

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=1, ensure_ascii=False)

    print(f"Manifest tersimpan di {args.out}")
    print(f"  jumlah file    : {manifest['jumlah_file']}")
    print(f"  per kelas      : {kelas}")
    print(f"  dataset_sha256 : {manifest['dataset_sha256']}")


if __name__ == "__main__":
    main()
