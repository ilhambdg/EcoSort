"""Merangkum hasil eksperimen resource menjadi tabel dan grafik.

Pemakaian (dari root repo):
    pip install pandas matplotlib
    python3 experiments/analyze.py                 # membaca experiments/results/*/
    python3 experiments/analyze.py folder_lain     # folder hasil lain

Keluaran (di folder hasil):
    summary.csv, summary.md   tabel ringkasan semua skenario
    latensi.png               p95 dan p99 per skenario
    throughput.png            request per detik per skenario
    resource.png              CPU throttling dan memori puncak terhadap limit
"""
import os
import re
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

HASIL = sys.argv[1] if len(sys.argv) > 1 else "experiments/results"

# Warna: slot kategorikal 1 (biru) dan 2 (oranye), permukaan putih, teks gelap.
BIRU, ORANYE, MERAH = "#257de0", "#f47230", "#dc3c3d"
INK, INK2, GRID, SUMBU = "#191919", "#666666", "#e7e7e7", "#c2c2c2"


# ---------------------------------------------------------------- pembaca berkas
def baca_params(folder):
    p = {}
    path = os.path.join(folder, "params.txt")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for baris in f:
                if "=" in baris:
                    k, v = baris.strip().split("=", 1)
                    p[k] = v
    return p


def pasangan(teks):
    """'a 1 b 2 c 3' -> {'a': 1.0, 'b': 2.0, 'c': 3.0} (abaikan nilai bukan angka)."""
    t = teks.split()
    hasil = {}
    for i in range(0, len(t) - 1, 2):
        if re.fullmatch(r"-?\d+(\.\d+)?", t[i + 1]):
            hasil[t[i]] = float(t[i + 1])
    return hasil


def baca_cgroup(path):
    """Berkas snapshot: 'pod|isi cpu.stat|peak <byte>|isi memory.events' per baris."""
    hasil = {}
    if not os.path.exists(path):
        return hasil
    with open(path, encoding="utf-8") as f:
        for baris in f:
            bagian = baris.rstrip("\n").split("|")
            if len(bagian) < 4:
                continue
            pod, cpu, peak, events = bagian[:4]
            c = pasangan(cpu)
            e = pasangan(events)
            angka = re.findall(r"\d+", peak)
            hasil[pod] = {
                "periods": c.get("nr_periods", 0.0),
                "throttled": c.get("nr_throttled", 0.0),
                "peak_mib": float(angka[0]) / 1048576 if angka else None,
                "oom_kill": e.get("oom_kill", 0.0),
            }
    return hasil


def persen_throttled(sebelum, sesudah):
    """Persentase periode CFS yang di-throttle selama beban (selisih sesudah - sebelum)."""
    periode = throttled = 0.0
    for pod, a in sesudah.items():
        b = sebelum.get(pod, {"periods": 0.0, "throttled": 0.0})
        dp, dt = a["periods"] - b["periods"], a["throttled"] - b["throttled"]
        if dp < 0 or dt < 0:  # container restart: hitungan mulai dari nol lagi
            dp, dt = a["periods"], a["throttled"]
        periode += dp
        throttled += dt
    return 100.0 * throttled / periode if periode > 0 else None


def baca_skenario(folder):
    stats_path = os.path.join(folder, "locust_stats.csv")
    if not os.path.exists(stats_path):
        return None
    st = pd.read_csv(stats_path)
    agg = st[st["Name"] == "Aggregated"]
    if agg.empty:
        return None
    a = agg.iloc[0]
    p = baca_params(folder)

    baris = {
        "skenario": os.path.basename(folder),
        "cpu_limit": p.get("cpu_limit", ""),
        "mem_limit": p.get("mem_limit", ""),
        "threads": p.get("threads", ""),
        "mode": p.get("mode", ""),
        "request": int(a["Request Count"]),
        "gagal": int(a["Failure Count"]),
        "gagal_pct": round(100.0 * a["Failure Count"] / a["Request Count"], 1) if a["Request Count"] else 0.0,
        "rps": round(float(a["Requests/s"]), 2),
        "p50_ms": float(a["50%"]),
        "p95_ms": float(a["95%"]),
        "p99_ms": float(a["99%"]),
    }

    # kubectl top (pod model-service)
    top_path = os.path.join(folder, "top.csv")
    cpu_puncak = mem_puncak_top = None
    if os.path.exists(top_path):
        top = pd.read_csv(top_path)
        top = top[top["pod"].astype(str).str.startswith("model-service")]
        if not top.empty:
            cpu_puncak = float(pd.to_numeric(top["cpu_m"], errors="coerce").max())
            mem_puncak_top = float(pd.to_numeric(top["mem_mi"], errors="coerce").max())
    baris["cpu_puncak_m"] = cpu_puncak

    # cgroup (konsep OS: CFS throttling dan memori puncak)
    sebelum = baca_cgroup(os.path.join(folder, "cgroup_sebelum.txt"))
    sesudah = baca_cgroup(os.path.join(folder, "cgroup_sesudah.txt"))
    puncak = [v["peak_mib"] for v in sesudah.values() if v["peak_mib"] is not None]
    baris["mem_puncak_mi"] = round(max(puncak), 0) if puncak else mem_puncak_top
    thr = persen_throttled(sebelum, sesudah)
    baris["throttled_pct"] = round(thr, 1) if thr is not None else None

    # restart dan OOMKilled
    restart, oom = 0, False
    pods_path = os.path.join(folder, "pods.tsv")
    if os.path.exists(pods_path):
        with open(pods_path, encoding="utf-8") as f:
            for l in f:
                kol = l.rstrip("\n").split("\t")
                if len(kol) >= 2 and kol[1].isdigit():
                    restart += int(kol[1])
                if len(kol) >= 3 and kol[2] == "OOMKilled":
                    oom = True
    baris["restart"] = restart
    baris["oomkilled"] = "ya" if oom else "tidak"

    # jumlah replika maksimum
    rep_path = os.path.join(folder, "replicas.csv")
    if os.path.exists(rep_path):
        rep = pd.read_csv(rep_path)
        baris["replika_maks"] = int(pd.to_numeric(rep["ready_replicas"], errors="coerce").max())
    else:
        baris["replika_maks"] = None
    return baris


def urutan(nama):
    """cpu-* dulu, lalu mem-*, lalu sisanya; di dalam kelompok urut menurut angka limit."""
    m = re.match(r"([a-z0-9]+)-(\d+)", nama)
    grup = {"cpu": 0, "mem": 1}.get(m.group(1), 2) if m else 2
    angka = int(m.group(2)) if m else 0
    return (grup, angka, nama)


# ---------------------------------------------------------------- grafik
def siapkan_sumbu(ax, judul, ylabel):
    ax.set_facecolor("white")
    ax.set_title(judul, loc="left", color=INK, fontsize=12, pad=12)
    ax.set_ylabel(ylabel, color=INK2, fontsize=10)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for sisi in ("top", "right", "left"):
        ax.spines[sisi].set_visible(False)
    ax.spines["bottom"].set_color(SUMBU)
    ax.tick_params(colors=INK2, labelsize=9, length=0)


def label_x(df):
    out = []
    for _, r in df.iterrows():
        teks = r["skenario"]
        if r["gagal_pct"] and r["gagal_pct"] >= 1:
            teks += f"\n{r['gagal_pct']:.0f}% gagal"
        out.append(teks)
    return out


def simpan(fig, nama):
    path = os.path.join(HASIL, nama)
    fig.savefig(path, dpi=150, facecolor="white", bbox_inches="tight")
    plt.close(fig)
    print("grafik:", path)


def grafik_latensi(df):
    x = range(len(df))
    lebar = 0.38
    fig, ax = plt.subplots(figsize=(max(7, 1.1 * len(df) + 2), 4.6), facecolor="white")
    ax.bar([i - lebar / 2 for i in x], df["p95_ms"], lebar, color=BIRU, edgecolor="white", linewidth=1.5, label="p95")
    ax.bar([i + lebar / 2 for i in x], df["p99_ms"], lebar, color=ORANYE, edgecolor="white", linewidth=1.5, label="p99")
    ax.set_xticks(list(x))
    ax.set_xticklabels(label_x(df), rotation=30, ha="right")
    siapkan_sumbu(ax, "Waktu respons p95 dan p99 per skenario", "milidetik")
    ax.legend(frameon=False, labelcolor=INK2, fontsize=9, loc="lower right", bbox_to_anchor=(1, 1.02), ncol=2)
    simpan(fig, "latensi.png")


def grafik_throughput(df):
    x = range(len(df))
    fig, ax = plt.subplots(figsize=(max(7, 1.1 * len(df) + 2), 4.2), facecolor="white")
    ax.bar(list(x), df["rps"], 0.5, color=BIRU, edgecolor="white", linewidth=1.5)
    ax.set_xticks(list(x))
    ax.set_xticklabels(label_x(df), rotation=30, ha="right")
    siapkan_sumbu(ax, "Request per detik per skenario", "request/detik")
    simpan(fig, "throughput.png")


def grafik_resource(df):
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(max(11, 2.0 * len(df) + 3), 4.6), facecolor="white")
    x = list(range(len(df)))
    thr = df["throttled_pct"].astype(float)
    a1.bar(x, thr.fillna(0), 0.5, color=BIRU, edgecolor="white", linewidth=1.5)
    a1.set_xticks(x)
    a1.set_xticklabels(df["skenario"], rotation=30, ha="right")
    siapkan_sumbu(a1, "Periode CPU yang di-throttle (CFS)", "persen periode")

    mem = df["mem_puncak_mi"].astype(float)
    a2.bar(x, mem.fillna(0), 0.5, color=BIRU, edgecolor="white", linewidth=1.5, label="memori puncak")
    batas = []
    for v in df["mem_limit"]:
        m = re.match(r"(\d+(?:\.\d+)?)(Mi|Gi)", str(v))
        batas.append(float(m.group(1)) * (1024 if m.group(2) == "Gi" else 1) if m else None)
    a2.scatter(x, batas, marker="_", s=900, color=INK, linewidths=2, zorder=3, label="limit memori")
    for i, (oom, restart) in enumerate(zip(df["oomkilled"], df["restart"])):
        if oom == "ya":
            a2.annotate("OOMKilled", (i, max(mem.fillna(0).iloc[i], batas[i] or 0)), xytext=(0, 8),
                        textcoords="offset points", ha="center", color=MERAH, fontsize=9, fontweight="bold")
    a2.set_xticks(x)
    a2.set_xticklabels(df["skenario"], rotation=30, ha="right")
    siapkan_sumbu(a2, "Memori puncak dan limit", "MiB")
    a2.legend(frameon=False, labelcolor=INK2, fontsize=9, loc="lower right", bbox_to_anchor=(1, 1.02), ncol=2)
    puncak_y = max([v for v in list(mem.fillna(0)) + [b or 0 for b in batas]] + [1])
    a2.set_ylim(0, puncak_y * 1.15)
    fig.tight_layout(w_pad=3)
    simpan(fig, "resource.png")


# ---------------------------------------------------------------- tabel
def tulis_markdown(df, path):
    kolom = list(df.columns)
    with open(path, "w", encoding="utf-8") as f:
        f.write("| " + " | ".join(kolom) + " |\n")
        f.write("| " + " | ".join("---" for _ in kolom) + " |\n")
        for _, r in df.iterrows():
            sel = ["" if pd.isna(v) else (f"{v:g}" if isinstance(v, float) else str(v)) for v in r]
            f.write("| " + " | ".join(sel) + " |\n")
    print("tabel:", path)


def main():
    if not os.path.isdir(HASIL):
        sys.exit(f"Folder {HASIL} tidak ada. Jalankan eksperimen dulu (experiments/run_experiment.sh).")
    baris = []
    for nama in sorted(os.listdir(HASIL), key=urutan):
        folder = os.path.join(HASIL, nama)
        if os.path.isdir(folder):
            b = baca_skenario(folder)
            if b:
                baris.append(b)
    if not baris:
        sys.exit(f"Belum ada hasil di {HASIL} (cari berkas locust_stats.csv di tiap folder skenario).")

    df = pd.DataFrame(baris)
    df.to_csv(os.path.join(HASIL, "summary.csv"), index=False)
    tulis_markdown(df, os.path.join(HASIL, "summary.md"))
    print()
    print(df.to_string(index=False))
    print()
    grafik_latensi(df)
    grafik_throughput(df)
    grafik_resource(df)


if __name__ == "__main__":
    main()
