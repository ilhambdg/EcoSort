# Makefile EcoSort - jalan pintas untuk perintah yang sering dipakai. Ketik: make help

TAG ?= 0.1
REGISTRY ?=
DATA ?=

.DEFAULT_GOAL := help
.PHONY: help up down build deploy status open demo-selfhealing rollout-update rollout-undo image-sizes push venv mlflow-server mlflow-log dataset-manifest test-images profile experiments reset analyze

help: ## Tampilkan daftar perintah
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  make %-18s %s\n", $$1, $$2}'

up: ## [Docker] Jalankan 3 layanan dengan Docker Compose (buka http://localhost:8080)
	docker compose -f docker/docker-compose.yml up --build

down: ## [Docker] Matikan Docker Compose
	docker compose -f docker/docker-compose.yml down

build: ## [K8s] Build image langsung di dalam minikube
	eval $$(minikube docker-env) && \
	docker build -t ecosort-model-service:$(TAG) -f docker/Dockerfile.model . && \
	docker build -t ecosort-backend:$(TAG) -f docker/Dockerfile.backend app/backend && \
	docker build -t ecosort-frontend:$(TAG) -f docker/Dockerfile.frontend app/frontend

deploy: ## [K8s] Jalankan k8s/deploy.sh (build + apply + pantau pod)
	bash k8s/deploy.sh

status: ## [K8s] Lihat pod, service, HPA, dan pemakaian resource
	kubectl -n ecosort get pods,svc,hpa -o wide
	kubectl -n ecosort top pods || true

open: ## [K8s] Buka aplikasi (alamat NodePort frontend)
	minikube service frontend -n ecosort --url

demo-selfhealing: ## [K8s] Demo self-healing: hapus 1 pod model-service, ukur pemulihan
	bash k8s/demo-selfhealing.sh

rollout-update: ## [K8s] Rolling update ke image TAG baru (materi Langkah 6.2), contoh: make rollout-update TAG=0.2
	kubectl -n ecosort set image deployment/model-service model-service=ecosort-model-service:$(TAG)
	kubectl -n ecosort rollout status deployment/model-service

rollout-undo: ## [K8s] Rollback ke versi sebelumnya (materi Langkah 6.3)
	kubectl -n ecosort rollout undo deployment/model-service
	kubectl -n ecosort rollout status deployment/model-service

image-sizes: ## [Docker] Catat ukuran image ke docs/image-sizes.md
	mkdir -p docs
	(echo '# Ukuran image'; echo; echo '| Image | Ukuran |'; echo '|---|---|'; \
	 docker images --format '| {{.Repository}}:{{.Tag}} | {{.Size}} |' | grep '^| ecosort-') > docs/image-sizes.md
	@cat docs/image-sizes.md

push: ## [Registry] Push image ke registry, contoh: make push REGISTRY=ghcr.io/namauser (perlu docker login)
	@test -n "$(REGISTRY)" || (echo 'Isi REGISTRY, contoh: make push REGISTRY=ghcr.io/namauser'; exit 1)
	for s in model-service backend frontend; do \
	  docker tag ecosort-$$s:$(TAG) $(REGISTRY)/ecosort-$$s:$(TAG) && docker push $(REGISTRY)/ecosort-$$s:$(TAG); \
	done

venv: ## [MLOps] Buat virtualenv untuk MLflow
	python3 -m venv .venv-mlops && .venv-mlops/bin/pip install -r mlops/requirements.txt

mlflow-server: ## [MLOps] Jalankan server MLflow di http://127.0.0.1:5000 (biarkan terbuka)
	.venv-mlops/bin/mlflow server --backend-store-uri sqlite:///mlops/mlflow.db --artifacts-destination mlops/mlartifacts --host 127.0.0.1 --port 5000

mlflow-log: ## [MLOps] Catat hasil training + daftarkan model ke Model Registry
	.venv-mlops/bin/python mlops/log_to_mlflow.py --tracking-uri http://127.0.0.1:5000

dataset-manifest: ## [MLOps] Hash dataset, contoh: make dataset-manifest DATA=/path/dataset-resized
	@test -n "$(DATA)" || (echo 'Isi DATA=/path/ke/dataset-resized'; exit 1)
	python3 mlops/dataset_manifest.py --data-dir $(DATA)

test-images: ## [Eksperimen] Buat gambar uji kecil dan besar
	python3 experiments/make_test_images.py

profile: ## [Eksperimen] Profiling Docker --cpus/--memory (materi Docker Langkah 9)
	bash experiments/profile_docker.sh

experiments: ## [Eksperimen] Jalankan semua skenario beban di Kubernetes (lama, +-30-40 menit)
	bash experiments/run_all.sh

reset: ## [Eksperimen] Kembalikan cluster ke konfigurasi k8s/
	bash experiments/reset.sh

analyze: ## [Eksperimen] Buat tabel dan grafik dari hasil eksperimen
	python3 experiments/analyze.py
