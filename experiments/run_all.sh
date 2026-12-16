#!/bin/bash
# Menjalankan seluruh skenario eksperimen sesuai proposal secara berurutan.
# Perkiraan waktu: sekitar 25 sampai 35 menit. Boleh dihentikan (Ctrl+C) dan
# dilanjutkan: tiap skenario menyimpan hasil di folder sendiri.
#
# Pemakaian: ./experiments/run_all.sh
set -euo pipefail
cd "$(dirname "$0")/.."
E=./experiments/run_experiment.sh

echo "##### Skenario 1: limit CPU (H1) #####"
# Tiga limit CPU, jumlah thread PyTorch bawaan
$E cpu-250m   250m  512Mi default
$E cpu-500m   500m  512Mi default
$E cpu-1000m  1000m 512Mi default
# Thread disesuaikan dengan limit (1 thread) pada dua limit terkecil
$E cpu-250m-t1 250m 512Mi 1
$E cpu-500m-t1 500m 512Mi 1

echo "##### Skenario 2: limit memori, gambar resolusi tinggi (H2) #####"
IMG_SET=besar USERS=30 $E mem-256Mi 1000m 256Mi default
IMG_SET=besar USERS=30 $E mem-512Mi 1000m 512Mi default
IMG_SET=besar USERS=30 $E mem-1Gi   1000m 1Gi   default

echo "##### Skenario 3: HPA dibanding jumlah pod tetap (H3) #####"
DURATION=300s USERS=40 SPAWN=4 $E s3-tetap-1pod 500m 512Mi default fixed
DURATION=300s USERS=40 SPAWN=4 $E s3-hpa-1-4pod 500m 512Mi default hpa

echo
echo "Semua skenario selesai. Kembalikan konfigurasi dan buat ringkasan:"
echo "  ./experiments/reset.sh"
echo "  python3 experiments/analyze.py"
