#!/bin/bash
set -e

echo "1. Mengarahkan Docker ke daemon minikube..."
eval $(minikube docker-env)

echo "2. Build Docker images..."
docker build -t ecosort-model-service:0.1 -f docker/Dockerfile.model app/model-service
docker build -t ecosort-backend:0.1 -f docker/Dockerfile.backend app/backend
docker build -t ecosort-frontend:0.1 -f docker/Dockerfile.frontend app/frontend

echo "3. Menerapkan manifest Kubernetes..."
kubectl apply -f k8s/00-namespace.yaml
kubectl apply -f k8s/

echo "4. Memantau status pod..."
kubectl get pods -n ecosort -w