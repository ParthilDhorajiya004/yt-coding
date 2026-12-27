# Rebuild .venv-guj-voice and restore IndicF5 + Vocos models strictly on D: drive
$ErrorActionPreference = "Stop"
$ytDir = "D:\rudy youtube\yt coding"
$venvDir = Join-Path $ytDir ".venv-guj-voice"
$cacheDir = Join-Path $ytDir ".pip-cache"
$tmpDir = Join-Path $ytDir ".tmp"
$hfDir = Join-Path $ytDir ".hf_models"

New-Item -ItemType Directory -Force -Path $cacheDir, $tmpDir, $hfDir | Out-Null
$env:PIP_CACHE_DIR = $cacheDir
$env:TEMP = $tmpDir
$env:TMP = $tmpDir
$env:HF_HOME = $hfDir
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"
$env:TORCH_COMPILE_DISABLE = "1"

if (Test-Path $venvDir) {
    Write-Host "Removing half-deleted .venv-guj-voice..."
    Remove-Item -Recurse -Force $venvDir
}

Write-Host "Creating clean Python 3.10 venv on D:..."
& "C:\Python310\python.exe" -m venv $venvDir
$py = Join-Path $venvDir "Scripts\python.exe"

& $py -m pip install --upgrade pip setuptools wheel
& $py -m pip install "numpy==1.26.4" "torch==2.4.1+cu118" "torchaudio==2.4.1+cu118" --index-url https://download.pytorch.org/whl/cu118

$constraints = Join-Path $tmpDir "voice-constraints.txt"
@"
numpy==1.26.4
scipy==1.13.1
transformers==4.46.3
huggingface-hub>=0.25.0,<1.0
torch==2.4.1+cu118
torchaudio==2.4.1+cu118
"@ | Set-Content -Path $constraints -Encoding ASCII

& $py -m pip install -c $constraints `
  "numpy==1.26.4" `
  "transformers==4.46.3" `
  "scipy==1.13.1" `
  "huggingface-hub>=0.25.0,<1.0" `
  "accelerate>=0.33.0" `
  "datasets>=2.18.0,<4.0.0" `
  soundfile librosa safetensors requests `
  transformers_stream_generator tomli click matplotlib "tqdm>=4.65.0" `
  munch einops descript-audio-codec vocos `
  "ema_pytorch>=0.5.2" torchdiffeq "x_transformers>=1.31.14" `
  cached_path "hydra-core>=1.3.0" pydub jieba pypinyin `
  protobuf sentencepiece certifi PyYAML python-dotenv webrtcvad-wheels

& $py -m pip install --no-deps -e (Join-Path $ytDir "tools\parler-tts")
& $py -m pip install --no-deps -e (Join-Path $ytDir "tools\IndicF5")

& $py -c "import torch, torchaudio, numpy, transformers, parler_tts, f5_tts, soundfile, librosa, dac, munch, einops, vocos, requests; print('VENV_OK|torch=', torch.__version__, '|cuda=', torch.cuda.is_available(), '|gpu=', torch.cuda.get_device_name(0))"

# Restore ai4bharat/IndicF5 and charactr/vocos-mel-24khz weights into D:\rudy youtube\yt coding\.hf_models
@'
import os, requests, shutil
from pathlib import Path
from dotenv import load_dotenv
from huggingface_hub import snapshot_download, hf_hub_download

yt = Path(r"D:\rudy youtube\yt coding")
load_dotenv(yt / ".env")
tok = os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN")

print("Downloading IndicF5 repo metadata & code...")
snap_dir = Path(snapshot_download(
    "ai4bharat/IndicF5",
    ignore_patterns=["*.safetensors", "*.bin", "*.pt"],
    token=tok,
))
snap_weight = snap_dir / "model.safetensors"
blob_dir = snap_dir.parent.parent / "blobs"
blob_dir.mkdir(parents=True, exist_ok=True)
blob = blob_dir / "ba7f3671180fb7784e24bd1dafc96e729a38ce02e7f6d3877cdef32525a1865c"
tmp = Path(str(blob) + ".part")

if not snap_weight.exists() or snap_weight.stat().st_size != 1402789408:
    url = "https://huggingface.co/ai4bharat/IndicF5/resolve/main/model.safetensors"
    hdr = {"Authorization": f"Bearer {tok}"} if tok else {}
    start = tmp.stat().st_size if tmp.exists() else 0
    if start > 0:
        hdr["Range"] = f"bytes={start}-"
    with requests.get(url, headers=hdr, stream=True, timeout=60) as r:
        r.raise_for_status()
        total = int(r.headers.get("Content-Length", 0)) + start
        done = start
        next_log = done + 200_000_000
        with open(tmp, "ab" if start else "wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    f.write(chunk)
                    done += len(chunk)
                    if done >= next_log or done >= total:
                        print(f"IndicF5 weights: {done/1e6:.1f}/{total/1e6:.1f} MB", flush=True)
                        next_log = done + 200_000_000
    os.replace(tmp, blob)
    shutil.copy2(blob, snap_weight)

print("Downloading charactr/vocos-mel-24khz...")
hf_hub_download("charactr/vocos-mel-24khz", "config.yaml")
hf_hub_download("charactr/vocos-mel-24khz", "pytorch_model.bin")
print("RESTORED_HF_MODELS_OK")
'@ | & $py -

