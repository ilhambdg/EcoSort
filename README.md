# EcoSort

Aplikasi klasifikasi sampah:

```
Browser -> frontend (nginx :8080) -> backend (FastAPI :8000) -> model-service (FastAPI + PyTorch :8000)
```

Lima konsep UAS: AI (MobileNetV3-Small, akurasi uji 0.901), Docker (multi-stage, non-root), Kubernetes
(Deployment, Service, ConfigMap, HPA, probe), MLOps (MLflow, hash dataset, versi model), Resource Management
(limit CPU/memori, eksperimen throttling dan OOM).

## Struktur
```
app/          frontend, backend, model-service
model/        notebook training, hasil, model card (README.md), evaluate.py
docker/       Dockerfile ketiga layanan + docker-compose.yml
k8s/          manifest Kubernetes + deploy.sh + demo-selfhealing.sh
mlops/        log_to_mlflow.py, dataset_manifest.py
experiments/  load test, profiling, eksperimen resource, analisis
docs/         laporan dan presentasi
Makefile      jalan pintas (ketik: make help)
```

## Menjalankan
Docker Compose: `make up`, buka http://localhost:8080, matikan dengan `make down`.

Kubernetes (minikube): `minikube start`, `minikube addons enable metrics-server`, `make deploy`, `make open`.

Uji self-healing: `make demo-selfhealing`. Eksperimen resource dan MLOps: lihat `experiments/README.md` dan `mlops/log_to_mlflow.py`.

## Lisensi
MIT (lihat `LICENSE`). Dataset TrashNet: lihat sitasi di `model/README.md`.
