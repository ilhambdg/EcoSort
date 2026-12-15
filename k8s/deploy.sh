#!/bin/bash
set -e cd "$(dirname "$0")/.."

echo "1. Mengarahkan Docker ke daemon minikube..."
eval $(minikube docker-env)
minikube addons enable metrics-server

echo "2. Build Docker images..."
docker build -t ecosort-model-service:0.1 -f docker/Dockerfile.model .
docker build -t ecosort-backend:0.1 -f docker/Dockerfile.backend app/backend
docker build -t ecosort-frontend:0.1 -f docker/Dockerfile.frontend app/frontend

echo "3. Menerapkan manifest Kubernetes..."
kubectl apply -f k8s/00-namespace.yaml
kubectl apply -f k8s/

echo "4. Memantau status pod..."
kubectl get pods -n ecosort -w
