#!/usr/bin/env bash
# Demo self-healing (materi K8s Langkah 5): hapus satu pod model-service saat ada trafik,
# lalu lihat Kubernetes membuat pod pengganti dan berapa request yang gagal.
# Pemakaian (dari root repo):  bash k8s/demo-selfhealing.sh [deployment]   (default: model-service)
# Catatan: jalankan setelah `make deploy` dan `python3 experiments/make_test_images.py`. Dengan replicas 1 akan ada request gagal;
# dengan replicas 2 (pod cadangan) request seharusnya tetap berhasil.
set -u
NS=${NS:-ecosort}
DEP=${1:-model-service}
PORT=${LOCAL_PORT:-18090}
OUT=experiments/results/selfhealing_$(date +%Y%m%d_%H%M%S).txt
mkdir -p experiments/results

kubectl -n "$NS" port-forward svc/frontend "$PORT":80 >/dev/null 2>&1 &
PF=$!
trap 'kill $PF 2>/dev/null' EXIT
sleep 3

echo "== Pod sebelum ==" | tee "$OUT"
kubectl -n "$NS" get pods -l app="$DEP" -o wide | tee -a "$OUT"

# gambar uji: dibuat oleh experiments/make_test_images.py (atau isi IMG=/path/gambar.jpg)
IMG=${IMG:-experiments/sample_images/kecil_01.jpg}
if [ ! -f "$IMG" ]; then
  echo "Gambar uji tidak ada: $IMG. Jalankan dulu: python3 experiments/make_test_images.py"; exit 1
fi

# trafik latar: 1 request/0.5 detik ke /api/classify (frontend -> backend -> model-service)
LOG=$(mktemp)
( while true; do
    code=$(curl -s -o /dev/null -m 5 -w "%{http_code}" -F "file=@$IMG" "http://127.0.0.1:$PORT/api/classify" || echo 000)
    echo "$(date +%s.%N) $code" >> "$LOG"; sleep 0.5
  done ) &
LOOP=$!
sleep 4

POD=$(kubectl -n "$NS" get pods -l app="$DEP" -o jsonpath='{.items[0].metadata.name}')
echo; echo "== Menghapus pod $POD ==" | tee -a "$OUT"
T0=$(date +%s.%N)
kubectl -n "$NS" delete pod "$POD" --wait=false | tee -a "$OUT"
kubectl -n "$NS" rollout status deploy/"$DEP" --timeout=180s | tee -a "$OUT"
T1=$(date +%s.%N)
sleep 4
kill $LOOP 2>/dev/null

TOTAL=$(wc -l < "$LOG"); GAGAL=$(awk '$2!=200' "$LOG" | wc -l)
{
  echo; echo "== Pod sesudah =="; kubectl -n "$NS" get pods -l app="$DEP" -o wide
  echo; echo "== Hasil =="
  echo "Waktu sampai deployment kembali siap : $(awk -v a="$T0" -v b="$T1" 'BEGIN{printf "%.1f", b-a}') detik"
  echo "Total request selama demo            : $TOTAL"
  echo "Request gagal (bukan HTTP 200)       : $GAGAL"
} | tee -a "$OUT"
echo; echo "Disimpan di $OUT"
