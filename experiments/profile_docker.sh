#!/bin/bash
# Profiling model-service di Docker, mengikuti materi "Docker for AI" Langkah 9
# (docker run --cpus / --memory, docker stats, cgroups).
#
# Tujuan: mengetahui berapa memori puncak dan CPU yang sebenarnya dibutuhkan model-service,
# sebagai dasar menentukan requests dan limits di k8s/10-model.yaml (syarat Resource Management:
# nilai ditentukan dari profiling, bukan perkiraan).
#
# Prasyarat: image sudah ada (docker compose -f docker/docker-compose.yml build) dan gambar uji
# sudah dibuat (python3 experiments/make_test_images.py).
#
# Pemakaian: ./experiments/profile_docker.sh [image]
#   image   default ecosort-model-service:0.1
# Variabel opsional:
#   N=30        jumlah request per konfigurasi
#   PORT=18000  port lokal
#   CONFIGS="CPU:MEMORI ..."  mis. CONFIGS="0.5:512m 1:256m"; tanda "-" berarti tanpa batas
#
# Hasil: experiments/results/profiling.csv

set -euo pipefail
cd "$(dirname "$0")/.."

IMAGE=${1:-ecosort-model-service:0.1}
N=${N:-30}
PORT=${PORT:-18000}
CONFIGS=${CONFIGS:-"-:- 0.25:1g 0.5:1g 1:1g 1:512m 1:256m 1:128m"}
OUT=experiments/results/profiling.csv
NAMA=ecosort-prof

files=(experiments/sample_images/kecil_* experiments/sample_images/besar_*)
[ -e "${files[0]}" ] || { echo "Belum ada gambar uji. Jalankan: python3 experiments/make_test_images.py"; exit 1; }
docker image inspect "$IMAGE" >/dev/null 2>&1 || { echo "Image $IMAGE belum ada. Jalankan: docker compose -f docker/docker-compose.yml build"; exit 1; }
mkdir -p experiments/results
TMP=$(mktemp)
trap 'docker rm -f "$NAMA" >/dev/null 2>&1 || true; rm -f "$TMP"' EXIT

# persentil dari daftar detik (stdin) -> milidetik
persen() {
  sort -n | awk -v p="$1" '{a[NR]=$1} END{
    if (NR==0) { print "NA"; exit }
    i=int(NR*p); if (i<NR*p) i++; if (i<1) i=1; if (i>NR) i=NR
    printf "%.0f\n", a[i]*1000 }'
}
# baca file di dalam container; kosong jika tidak ada
baca() { docker exec "$NAMA" cat "$1" 2>/dev/null | tr '\n' ' ' || true; }

echo "cpus,memori,startup_s,p50_ms,p95_ms,p99_ms,gagal,memori_puncak_mib,oom_killed,throttled_pct" > "$OUT"

for cfg in $CONFIGS; do
  cpus=${cfg%%:*}
  mem=${cfg##*:}
  args=()
  if [ "$cpus" != "-" ]; then args+=(--cpus="$cpus"); fi
  if [ "$mem" != "-" ]; then args+=(--memory="$mem"); fi

  echo
  echo "=== --cpus=$cpus --memory=$mem ==="
  docker rm -f "$NAMA" >/dev/null 2>&1 || true
  t0=$(date +%s.%N)
  docker run -d --name "$NAMA" "${args[@]}" -p "$PORT":8000 "$IMAGE" >/dev/null

  siap=0
  for _ in $(seq 1 120); do
    if curl -sf "http://localhost:$PORT/health" >/dev/null 2>&1; then siap=1; break; fi
    sleep 0.5
  done
  startup=$(awk -v a="$t0" -v b="$(date +%s.%N)" 'BEGIN{printf "%.1f", b-a}')

  : > "$TMP"
  gagal=0
  if [ "$siap" = "1" ]; then
    for _ in $(seq 1 "$N"); do
      f=${files[$((RANDOM % ${#files[@]}))]}
      r=$(curl -s -o /dev/null -w "%{http_code} %{time_total}" -F "file=@$f" "http://localhost:$PORT/predict" || echo "000 0")
      kode=${r%% *}
      waktu=${r##* }
      if [ "$kode" = "200" ]; then echo "$waktu" >> "$TMP"; else gagal=$((gagal + 1)); fi
    done
    docker stats --no-stream "$NAMA" || true
  else
    startup=NA
    gagal=$N
    echo "Container tidak siap (kemungkinan OOMKilled saat memuat model)."
  fi

  # memori puncak dan throttling dibaca dari cgroup (konsep OS)
  peak=$(baca /sys/fs/cgroup/memory.peak)
  [ -n "$peak" ] || peak=$(baca /sys/fs/cgroup/memory/memory.max_usage_in_bytes)
  cpustat=$(baca /sys/fs/cgroup/cpu.stat)
  [ -n "$cpustat" ] || cpustat=$(baca /sys/fs/cgroup/cpu/cpu.stat)
  oom=$(docker inspect -f '{{.State.OOMKilled}}' "$NAMA" 2>/dev/null || echo "NA")

  peak_mib=NA
  if [ -n "${peak// /}" ]; then peak_mib=$(awk -v b="$peak" 'BEGIN{printf "%.0f", b/1048576}'); fi
  thr=NA
  if [ -n "${cpustat// /}" ]; then
    thr=$(echo "$cpustat" | awk '{for(i=1;i<NF;i+=2) v[$i]=$(i+1); if (v["nr_periods"]>0) printf "%.1f", 100*v["nr_throttled"]/v["nr_periods"]; else print "NA"}')
  fi

  echo "$cpus,$mem,$startup,$(persen 0.50 < "$TMP"),$(persen 0.95 < "$TMP"),$(persen 0.99 < "$TMP"),$gagal,$peak_mib,$oom,$thr" >> "$OUT"
  docker rm -f "$NAMA" >/dev/null 2>&1 || true
done

echo
echo "Hasil profiling ($OUT):"
column -s, -t "$OUT" 2>/dev/null || cat "$OUT"
echo
echo "Cara memakai hasilnya:"
echo "  requests.memory = memori puncak pada konfigurasi tanpa batas, dibulatkan ke atas"
echo "  limits.memory   = sekitar 1,3 sampai 1,5 kali memori puncak (ruang untuk gambar besar)"
echo "  limits.cpu      = konfigurasi terkecil yang p95-nya masih bisa diterima dan throttled_pct rendah"
