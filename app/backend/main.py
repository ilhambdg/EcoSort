import io
import os
import time

import httpx
from fastapi import FastAPI, File, HTTPException, UploadFile
from PIL import Image

MODEL_SERVICE_URL = os.getenv("MODEL_SERVICE_URL", "http://model-service:8000")
APP_VERSION = os.getenv("APP_VERSION", "v1")
APP_ENV = os.getenv("APP_ENV", "production")
MAX_BYTES = int(os.getenv("MAX_UPLOAD_MB", "10")) * 1024 * 1024

SARAN = {
    "cardboard": "Daur ulang kardus: lipat dan jaga tetap kering.",
    "glass": "Daur ulang kaca: bilas, pisahkan dari pecahan.",
    "metal": "Daur ulang logam: bilas, pipihkan kaleng.",
    "paper": "Daur ulang kertas: jaga tetap kering dan bersih.",
    "plastic": "Daur ulang plastik: bilas dan keringkan.",
    "trash": "Sampah residu: buang ke tempat sampah umum.",
}

app = FastAPI(title="EcoSort Backend")
stats = {"total_requests": 0, "total_errors": 0}
latencies = []  # milidetik, 1000 permintaan terakhir


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/stats")
def get_stats():
    s = sorted(latencies)

    def q(p):
        return round(s[min(int(len(s) * p), len(s) - 1)], 2) if s else 0

    return {**stats,
            "avg_latency_ms": round(sum(s) / len(s), 2) if s else 0,
            "p95_latency_ms": q(0.95), "p99_latency_ms": q(0.99),
            "version": APP_VERSION, "env": APP_ENV}


@app.post("/classify")
async def classify(file: UploadFile = File(...)):
    start = time.perf_counter()
    stats["total_requests"] += 1
    try:
        data = await file.read()
        if len(data) > MAX_BYTES:
            raise HTTPException(413, "File terlalu besar")
        try:
            Image.open(io.BytesIO(data)).verify()
        except Exception:
            raise HTTPException(400, "File bukan gambar yang valid")

        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.post(f"{MODEL_SERVICE_URL}/predict",
                             files={"file": (file.filename, data, file.content_type)})
        r.raise_for_status()
        hasil = r.json()

        return {"label": hasil["label"], "confidence": hasil["confidence"],
                "saran": SARAN.get(hasil["label"], "Kelas tidak dikenal."),
                "pod": hasil.get("pod", "unknown"),
                "latency_ms": round((time.perf_counter() - start) * 1000, 2)}
    except HTTPException:
        stats["total_errors"] += 1
        raise
    except (httpx.HTTPError, KeyError, ValueError):
        stats["total_errors"] += 1
        raise HTTPException(502, "Model service tidak tersedia")
    finally:
        latencies.append((time.perf_counter() - start) * 1000)
        del latencies[:-1000]
