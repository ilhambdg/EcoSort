"""EcoSort model-service: menyajikan MobileNetV3-Small hasil fine-tuning (TrashNet)."""
import os

import torch
import torch.nn as nn
from fastapi import FastAPI, File, HTTPException, UploadFile
from PIL import Image
from torchvision import models, transforms

MODEL_PATH = os.getenv("MODEL_PATH", "model.pth")
APP_VERSION = os.getenv("APP_VERSION", "v1")
APP_ENV = os.getenv("APP_ENV", "production")
POD_NAME = os.getenv("HOSTNAME", "unknown")

# Jumlah thread PyTorch bisa diatur untuk eksperimen CPU limit (hipotesis H1).
# Kalau tidak diisi, PyTorch memakai default-nya.
if os.getenv("TORCH_NUM_THREADS"):
    torch.set_num_threads(int(os.environ["TORCH_NUM_THREADS"]))

# Cadangan jika checkpoint tidak membawa class_names (urutan sama dengan ImageFolder).
DEFAULT_CLASSES = ["cardboard", "glass", "metal", "paper", "plastic", "trash"]

# Praproses harus sama dengan eval_transform di notebook.
PREPROCESS = transforms.Compose([
    transforms.Resize(256),
    transforms.CenterCrop(224),
    transforms.ToTensor(),
    transforms.Normalize(mean=[0.485, 0.456, 0.406],
                         std=[0.229, 0.224, 0.225]),
])


def load_model(path):
    ckpt = torch.load(path, map_location="cpu", weights_only=True)
    state = ckpt["model_state_dict"] if "model_state_dict" in ckpt else ckpt
    classes = list(ckpt.get("class_names", DEFAULT_CLASSES))

    model = models.mobilenet_v3_small(weights=None)
    model.classifier[-1] = nn.Linear(model.classifier[-1].in_features, len(classes))
    model.load_state_dict(state)
    model.eval()
    return model, classes


# Model dimuat SEKALI saat start. Selama belum selesai, /health belum menjawab,
# sehingga readiness probe Kubernetes menahan trafik.
model, CLASSES = load_model(MODEL_PATH)

# Pemanasan: satu inferensi kosong agar request pertama tidak lambat (memengaruhi p99).
with torch.inference_mode():
    model(torch.zeros(1, 3, 224, 224))

app = FastAPI(title="EcoSort Model Service", version=APP_VERSION)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/predict")
def predict(file: UploadFile = File(...)):
    # Fungsi biasa (bukan async) agar FastAPI menjalankannya di threadpool
    # dan inferensi PyTorch tidak memblokir event loop.
    try:
        img = Image.open(file.file).convert("RGB")
    except Exception:
        raise HTTPException(400, "File bukan gambar yang valid")

    x = PREPROCESS(img).unsqueeze(0)
    with torch.inference_mode():
        probs = torch.softmax(model(x), dim=1)[0]
    conf, idx = probs.max(dim=0)

    return {"label": CLASSES[int(idx)],
            "confidence": round(float(conf), 4),
            "pod": POD_NAME,
            "version": APP_VERSION}
