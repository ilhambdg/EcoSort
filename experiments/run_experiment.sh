#!/bin/bash
# Menjalankan SATU skenario eksperimen resource pada model-service.
# Cara membaca hasilnya: lihat experiments/README.md.
#
# Pemakaian (dari mana saja):
#   ./experiments/run_experiment.sh <nama> <cpu_limit> <mem_limit> [threads] [mode]
#
#   nama       label skenario sekaligus nama folder hasil, mis. cpu-250m
#   cpu_limit  limit CPU model-service, mis. 250m atau 1000m
#   mem_limit  limit memori model-service, mis. 256Mi atau 1Gi
#   threads    jumlah thread PyTorch, atau "default" (bawaan PyTorch)  [default: default]
#   mode       fixed = jumlah pod tetap, tanpa HPA                     [default: fixed]
#              hpa   = HPA aktif (CPU 50%), maksimal 4 pod
#
# Variabel opsional (tulis di depan perintah):
#   USERS=20 SPAWN=5 DURATION=120s IMG_SET=campur REPLICAS=1 TUNE_BACKEND=1 NS=ecosort
#
# Contoh:
#   ./experiments/run_experiment.sh cpu-250m 250m 512Mi
#   IMG_SET=besar USERS=30 ./experiments/run_experiment.sh mem-256Mi 1000m 256Mi
#   DURATION=300s USERS=40 ./experiments/run_experiment.sh hpa-aktif 500m 512Mi default hpa

set -euo pipefail
cd "$(dirname "$0")/.."

NAMA=${1:?"Isi nama skenario, mis. cpu-250m"}
CPU=${2:?"Isi limit CPU, mis. 250m"}
MEM=${3:?"Isi limit memori, mis. 512Mi"}
THREADS=${4:-default}
MODE=${5:-fixed}

NS=${NS:-ecosort}
USERS=${USERS:-20}
SPAWN=${SPAWN:-5}
DURATION=${DURATION:-120s}
IMG_SET=${IMG_SET:-campur}
REPLICAS=${REPLICAS:-1}
TUNE_BACKEND=${TUNE_BACKEND:-1}
SAMPLE_EVERY=${SAMPLE_EVERY:-15}
LOCAL_PORT=${LOCAL_PORT:-18080}

OUT=experiments/results/$NAMA
mkdir -p "$OUT"

command -v kubectl >/dev/null || { echo "kubectl tidak ditemukan"; exit 1; }
command -v locust >/dev/null || { echo "locust belum terpasang. Jalankan: pip install locust"; exit 1; }
ls experiments/sample_images/* >/dev/null 2>&1 || { echo "Belum ada gambar uji. Jalankan: python3 experiments/make_test_images.py"; exit 1; }

# --- ubah satuan: 250m -> 250 ; 1 -> 1000 ; 1Gi -> 1024 ; 512Mi -> 512 ---
ke_milicore() { case "$1" in *m) echo "${1%m}" ;; *) awk -v v="$1" 'BEGIN{printf "%d", v*1000}' ;; esac; }
ke_mi() { case "$1" in *Gi) awk -v v="${1%Gi}" 'BEGIN{printf "%d", v*1024}' ;; *Mi) echo "${1%Mi}" ;; *) echo "satuan memori harus Mi atau Gi" >&2; exit 1 ;; esac; }
minimum() { if [ "$1" -lt "$2" ]; then echo "$1"; else echo "$2"; fi; }

CPU_M=$(ke_milicore "$CPU")
MEM_MI=$(ke_mi "$MEM")
# requests dibuat tetap (200m CPU, 256Mi memori) kecuali limit-nya lebih kecil
REQ_CPU=$(minimum "$CPU_M" 200)
REQ_MEM=$(minimum "$MEM_MI" 256)

echo "== Skenario: $NAMA | limit CPU $CPU, memori $MEM | thread $THREADS | mode $MODE =="

# --- 1. Terapkan konfigurasi (di-pause supaya hanya satu rollout) ---
kubectl -n "$NS" rollout pause deployment/model-service >/dev/null 2>&1 || true
kubectl -n "$NS" set resources deployment/model-service \
  --requests="cpu=${REQ_CPU}m,memory=${REQ_MEM}Mi" --limits="cpu=${CPU},memory=${MEM}" >/dev/null
if [ "$THREADS" = "default" ]; then
  kubectl -n "$NS" set env deployment/model-service TORCH_NUM_THREADS- >/dev/null
else
  kubectl -n "$NS" set env deployment/model-service TORCH_NUM_THREADS="$THREADS" >/dev/null
fi

kubectl -n "$NS" delete hpa model-service-hpa model-service --ignore-not-found >/dev/null
kubectl -n "$NS" scale deployment/model-service --replicas="$REPLICAS" >/dev/null
if [ "$MODE" = "hpa" ]; then
  kubectl -n "$NS" autoscale deployment/model-service --cpu-percent=50 --min="$REPLICAS" --max=4 >/dev/null
elif [ "$MODE" != "fixed" ]; then
  echo "mode harus fixed atau hpa"; exit 1
fi
kubectl -n "$NS" rollout resume deployment/model-service >/dev/null

# Backend dilonggarkan supaya yang diukur adalah model-service, bukan backend.
if [ "$TUNE_BACKEND" = "1" ]; then
  kubectl -n "$NS" set resources deployment/backend \
    --requests=cpu=100m,memory=128Mi --limits=cpu=1000m,memory=512Mi >/dev/null
fi

echo "Menunggu pod siap..."
kubectl -n "$NS" rollout status deployment/model-service --timeout=300s
kubectl -n "$NS" rollout status deployment/backend --timeout=300s
sleep 15

# --- 2. Catat parameter ---
cat > "$OUT/params.txt" <<EOF
nama=$NAMA
cpu_limit=$CPU
mem_limit=$MEM
cpu_request=${REQ_CPU}m
mem_request=${REQ_MEM}Mi
threads=$THREADS
mode=$MODE
replicas_awal=$REPLICAS
users=$USERS
spawn_rate=$SPAWN
durasi=$DURATION
img_set=$IMG_SET
tune_backend=$TUNE_BACKEND
waktu_mulai=$(date -Iseconds)
EOF

# --- 3. Fungsi bantu: baca file cgroup di dalam pod model-service ---
baca() { kubectl -n "$NS" exec "$1" -- cat "$2" 2>/dev/null | tr '\n' ' ' || true; }
snapshot() {
  : > "$1"
  for pod in $(kubectl -n "$NS" get pods -l app=model-service -o jsonpath='{.items[*].metadata.name}'); do
    cpu=$(baca "$pod" /sys/fs/cgroup/cpu.stat)
    [ -n "$cpu" ] || cpu=$(baca "$pod" /sys/fs/cgroup/cpu/cpu.stat)
    peak=$(baca "$pod" /sys/fs/cgroup/memory.peak)
    [ -n "$peak" ] || peak=$(baca "$pod" /sys/fs/cgroup/memory/memory.max_usage_in_bytes)
    ev=$(baca "$pod" /sys/fs/cgroup/memory.events)
    echo "$pod|$cpu|peak $peak|$ev" >> "$1"
  done
}

# --- 4. Port-forward ke frontend dan sampling kubectl top ---
kubectl -n "$NS" port-forward svc/frontend "$LOCAL_PORT":8080 >/dev/null 2>&1 &
PF_PID=$!
TOP_PID=""
cleanup() { kill "$PF_PID" ${TOP_PID:+"$TOP_PID"} 2>/dev/null || true; }
trap cleanup EXIT

for _ in $(seq 1 20); do
  curl -sf "http://localhost:$LOCAL_PORT/" >/dev/null 2>&1 && break
  sleep 1
done
curl -sf "http://localhost:$LOCAL_PORT/" >/dev/null || { echo "Frontend tidak terjangkau di port $LOCAL_PORT"; exit 1; }

echo "waktu,pod,cpu_m,mem_mi" > "$OUT/top.csv"
echo "waktu,ready_replicas" > "$OUT/replicas.csv"
(
  while true; do
    t=$(date +%H:%M:%S)
    kubectl -n "$NS" top pods --no-headers 2>/dev/null \
      | awk -v t="$t" '{gsub("m","",$2); gsub("Mi","",$3); print t","$1","$2","$3}' >> "$OUT/top.csv" || true
    r=$(kubectl -n "$NS" get deployment model-service -o jsonpath='{.status.readyReplicas}' 2>/dev/null || true)
    echo "$t,${r:-0}" >> "$OUT/replicas.csv"
    sleep "$SAMPLE_EVERY"
  done
) &
TOP_PID=$!

snapshot "$OUT/cgroup_sebelum.txt"

# --- 5. Load test ---
echo "Load test: $USERS pengguna, durasi $DURATION, gambar: $IMG_SET"
set +e
IMG_SET="$IMG_SET" locust -f experiments/locustfile.py --headless \
  -u "$USERS" -r "$SPAWN" -t "$DURATION" --host "http://localhost:$LOCAL_PORT" \
  --csv "$OUT/locust" --only-summary 2>&1 | tee "$OUT/locust_log.txt" | tail -n 12
set -e

# --- 6. Kumpulkan bukti setelah beban ---
snapshot "$OUT/cgroup_sesudah.txt"
kubectl -n "$NS" get pods -l app=model-service \
  -o jsonpath='{range .items[*]}{.metadata.name}{"\t"}{.status.containerStatuses[0].restartCount}{"\t"}{.status.containerStatuses[0].lastState.terminated.reason}{"\n"}{end}' \
  > "$OUT/pods.tsv"
kubectl -n "$NS" describe pods -l app=model-service > "$OUT/describe_pod.txt" 2>&1 || true
kubectl -n "$NS" get events --sort-by=.lastTimestamp > "$OUT/events.txt" 2>&1 || true
kubectl -n "$NS" get hpa > "$OUT/hpa.txt" 2>&1 || true
echo "waktu_selesai=$(date -Iseconds)" >> "$OUT/params.txt"

echo
echo "Selesai. Hasil ada di $OUT/"
echo "Ringkasan seluruh skenario: python3 experiments/analyze.py"
