#!/bin/bash
# Mengembalikan cluster ke konfigurasi di folder k8s/ setelah eksperimen.
# (run_experiment.sh mengubah resources, env TORCH_NUM_THREADS, dan HPA secara langsung.)
#
# Pemakaian: ./experiments/reset.sh
set -euo pipefail
cd "$(dirname "$0")/.."
NS=${NS:-ecosort}

kubectl -n "$NS" rollout resume deployment/model-service >/dev/null 2>&1 || true
kubectl -n "$NS" delete hpa model-service --ignore-not-found      # HPA buatan skenario 'hpa'
kubectl -n "$NS" set env deployment/model-service TORCH_NUM_THREADS- >/dev/null
kubectl apply -f k8s/
kubectl -n "$NS" rollout status deployment/model-service --timeout=300s
kubectl -n "$NS" rollout status deployment/backend --timeout=300s
kubectl -n "$NS" get pods,hpa
