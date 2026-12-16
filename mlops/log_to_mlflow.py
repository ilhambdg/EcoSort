"""Experiment tracking dan model registry: mencatat hasil training ke MLflow.

Training MobileNetV3-Small sudah dilakukan di Colab (model/eksperimen_mobilenetv3-small.ipynb).
Skrip ini mencatat hasilnya ke MLflow sebagai satu run: hyperparameter, metrik, artefak
(model, confusion matrix, tabel evaluasi, notebook), hash model dan hash dataset. Model lalu
didaftarkan ke Model Registry (versi 1, 2, ...) dengan alias "champion" untuk versi yang dipakai.

Catatan jujur untuk laporan: run ini dicatat SETELAH training selesai, dari berkas hasil.
Untuk training berikutnya, panggil mlflow.log_param / log_metric langsung di dalam loop training.

Langkah (dari root repo):
    pip install -r mlops/requirements.txt
    make mlflow-server              # terminal 1 (biarkan berjalan), buka http://127.0.0.1:5000
    make mlflow-log                 # terminal 2
    # atau langsung:
    python3 mlops/log_to_mlflow.py --tracking-uri http://127.0.0.1:5000
"""
import argparse
import csv
import hashlib
import json
import os
import subprocess

import mlflow
from mlflow import MlflowClient

# Hyperparameter diambil dari sel konfigurasi notebook training.
HYPERPARAMETER = {
    "arsitektur": "MobileNetV3-Small (torchvision)",
    "bobot_awal": "ImageNet (MobileNet_V3_Small_Weights.DEFAULT)",
    "optimizer": "AdamW",
    "learning_rate": 1e-4,
    "weight_decay": 1e-4,
    "scheduler": "ReduceLROnPlateau(mode=max, factor=0.5, patience=3)",
    "batch_size": 32,
    "epochs_maks": 30,
    "early_stopping_patience": 7,
    "ukuran_gambar": 224,
    "split": "80% latih / 10% validasi / 10% uji, stratified",
    "seed": 42,
    "augmentasi": "RandomResizedCrop(0.8-1.0), HorizontalFlip, ColorJitter(0.15)",
    "kelas": "cardboard, glass, metal, paper, plastic, trash",
}


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blok in iter(lambda: f.read(1024 * 1024), b""):
            h.update(blok)
    return h.hexdigest()


def git_commit():
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], stderr=subprocess.DEVNULL).decode().strip()
    except Exception:
        return "tidak-diketahui"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--tracking-uri", default="http://127.0.0.1:5000")
    ap.add_argument("--experiment", default="EcoSort-MobileNetV3Small")
    ap.add_argument("--results-dir", default="model/results_mobilenetv3")
    ap.add_argument("--notebook", default="model/eksperimen_mobilenetv3-small.ipynb")
    ap.add_argument("--dataset-manifest", default="mlops/dataset_manifest.json")
    ap.add_argument("--register-name", default="ecosort-mobilenetv3-small")
    args = ap.parse_args()

    csv_path = os.path.join(args.results_dir, "evaluation_results.csv")
    png_path = os.path.join(args.results_dir, "confusion_matrix.png")
    model_path = os.path.join(args.results_dir, "best_model.pth")
    for p in (csv_path, model_path):
        if not os.path.exists(p):
            raise SystemExit(f"Berkas tidak ditemukan: {p}")

    with open(csv_path, newline="", encoding="utf-8") as f:
        hasil = next(csv.DictReader(f))

    mlflow.set_tracking_uri(args.tracking_uri)
    mlflow.set_experiment(args.experiment)

    model_hash = sha256_file(model_path)
    with mlflow.start_run(run_name="mobilenetv3-small-trashnet") as run:
        mlflow.log_params(HYPERPARAMETER)
        mlflow.log_metrics({
            "best_epoch": float(hasil["Best Epoch"]),
            "val_accuracy": float(hasil["Validation Accuracy"]),
            "test_accuracy": float(hasil["Test Accuracy"]),
            "test_precision_macro": float(hasil["Test Precision"]),
            "test_recall_macro": float(hasil["Test Recall"]),
            "test_f1_macro": float(hasil["Test F1"]),
        })
        tags = {
            "model_sha256": model_hash,
            "git_commit": git_commit(),
            "sumber_training": "Google Colab (notebook)",
            "dicatat": "setelah training, dari berkas hasil",
        }
        if os.path.exists(args.dataset_manifest):
            with open(args.dataset_manifest, encoding="utf-8") as f:
                m = json.load(f)
            tags["dataset"] = m.get("dataset", "")
            tags["dataset_sha256"] = m["dataset_sha256"]
            tags["dataset_jumlah_file"] = str(m["jumlah_file"])
            mlflow.log_artifact(args.dataset_manifest, artifact_path="data")
        else:
            print(f"(peringatan) {args.dataset_manifest} belum ada, jalankan mlops/dataset_manifest.py dulu")
        mlflow.set_tags(tags)

        mlflow.log_artifact(csv_path, artifact_path="evaluasi")
        if os.path.exists(png_path):
            mlflow.log_artifact(png_path, artifact_path="evaluasi")
        if os.path.exists(args.notebook):
            mlflow.log_artifact(args.notebook, artifact_path="notebook")
        mlflow.log_artifact(model_path, artifact_path="model")
        run_id = run.info.run_id
        sumber = f"{run.info.artifact_uri}/model"

    # Model Registry: satu versi baru setiap skrip dijalankan
    client = MlflowClient()
    try:
        client.create_registered_model(
            args.register_name,
            description="Klasifikasi sampah 6 kelas (TrashNet), MobileNetV3-Small hasil fine-tuning.",
        )
    except mlflow.exceptions.MlflowException:
        pass  # sudah ada
    versi = client.create_model_version(
        name=args.register_name,
        source=sumber,
        run_id=run_id,
        description=f"test accuracy {float(hasil['Test Accuracy']):.4f}, macro-F1 {float(hasil['Test F1']):.4f}",
        tags={"model_sha256": model_hash},
    )
    client.set_registered_model_alias(args.register_name, "champion", versi.version)

    print()
    print(f"Run ID           : {run_id}")
    print(f"Model terdaftar  : {args.register_name} versi {versi.version} (alias: champion)")
    print(f"SHA-256 model    : {model_hash}")
    print(f"Buka MLflow      : {args.tracking_uri}")


if __name__ == "__main__":
    main()
