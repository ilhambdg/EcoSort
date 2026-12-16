# experiments/: eksperimen sistem (bukan eksperimen model)

Folder `model/` berisi eksperimen *machine learning* (akurasi, F1). Folder ini berisi eksperimen
*sistem operasi*: bagaimana layanan EcoSort berperilaku saat CPU dan memori dibatasi, saat beban naik,
dan saat pod mati. Datanya dipakai untuk bab "Analisis Sistem Operasi" di laporan
(CFS throttling, OOM killer, cgroup, scheduling, SIGTERM/SIGKILL).

## Urutan pemakaian (dari root repo)
| Langkah | Perintah | Materi | Hasil |
|---|---|---|---|
| 0 | `pip install locust pandas matplotlib pillow` | | |
| 1 | `make test-images` | | `experiments/sample_images/` (gambar kecil dan besar) |
| 2 | `make profile` | Docker Langkah 9 (`--cpus`, `--memory`, `docker stats`) | `experiments/results/profiling.csv` |
| 3 | `make deploy` lalu `make demo-selfhealing` | K8s Langkah 5 | `results/selfhealing_*.txt` |
| 4 | `make experiments` (30-40 menit) | K8s Langkah 6 (HPA, load test) | `results/<skenario>/` |
| 5 | `make reset` | | cluster kembali ke `k8s/` |
| 6 | `make analyze` | | `summary.md`, `latensi.png`, `throughput.png`, `resource.png` |

Jalankan `make reset` setiap eksperimen selesai atau gagal di tengah jalan.

## Skenario di `run_all.sh`
- Batas CPU 250m / 500m / 1000m, dan versi 1 thread (`TORCH_NUM_THREADS=1`): terlihat CFS throttling dan efek jumlah thread.
- Batas memori 256Mi / 512Mi / 1Gi dengan gambar besar: terlihat OOMKilled dan restart.
- Pod tetap 1 vs HPA 1-4 pod: dampak autoscaling pada latensi (p95/p99).

Satu skenario manual: `bash experiments/run_experiment.sh nama 500m 512Mi [threads] [fixed|hpa]`
(variabel: USERS, DURATION, IMG_SET, REPLICAS). Detail di komentar atas tiap skrip.

## Berkas
`locustfile.py` skrip beban, `make_test_images.py` pembuat gambar uji, `profile_docker.sh` profiling Docker,
`run_experiment.sh` satu skenario K8s, `run_all.sh` semua skenario, `reset.sh` pemulihan, `analyze.py` tabel dan grafik.

## Penting
Skrip K8s/Docker ditulis mengikuti perintah di materi tetapi belum bisa dijalankan terhadap cluster
asli saat dibuat. Jalankan satu skenario pendek dulu (`DURATION=30s`) untuk memastikan semuanya benar, lalu perbaiki jika perlu.
Angka hasil eksperimen adalah milik laptop Anda; jangan memakai angka contoh dari mana pun di laporan.
