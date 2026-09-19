"""Local Demucs worker and content-addressed vocal cache (no Qt dependency)."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys

MODEL = "htdemucs"
VERSION = "htdemucs-v1"


def cache_folder(source,root):
    digest = hashlib.sha256()
    with Path(source).open("rb") as stream:
        for block in iter(lambda:stream.read(1024*1024),b""):
            digest.update(block)
    return Path(root)/VERSION/digest.hexdigest()


def cached_vocals(source,root):
    folder = cache_folder(source,root)
    try:
        data = json.loads((folder/"complete.json").read_text(encoding="utf-8"))
        path = folder/"vocals.wav"
        if data["version"] == VERSION and path.stat().st_size == data["size"] and data["size"] > 44:
            return path
    except (OSError,ValueError,KeyError,TypeError):
        pass
    return None


def cached_mr(vocals):
    try:
        folder = Path(vocals).parent
        metadata = json.loads((folder/"complete.json").read_text(encoding="utf-8"))
        path = folder/"instrumental.wav"
        if metadata.get("version") == VERSION and path.stat().st_size == metadata.get("mr_size") and path.stat().st_size>44:
            return path
    except (OSError,ValueError,TypeError):
        pass
    return None


def separate(source,root,report):
    cached = cached_vocals(source,root)
    if cached and cached_mr(cached):
        return cached
    report({"type":"status","message":"보컬 분리 모델 준비 중… · 첫 실행은 모델을 내려받아요"})
    import numpy as np
    import torch
    import soundfile as sf
    import demucs.apply as apply
    from demucs.pretrained import get_model
    from tqdm import tqdm

    torch.set_num_threads(min(4,os.cpu_count() or 1))
    torch.hub.set_dir(str(Path(root).resolve()/"models"))
    model = get_model(MODEL)
    model.eval()
    executable = shutil.which("ffmpeg")
    if not executable and Path("C:/ffmpeg/bin/ffmpeg.exe").is_file():
        executable = "C:/ffmpeg/bin/ffmpeg.exe"
    if not executable:
        raise RuntimeError("보컬 분리에는 FFmpeg가 필요합니다.")
    report({"type":"status","message":"원곡을 분석용으로 읽는 중…"})
    result = subprocess.run([executable,"-v","error","-nostdin","-i",str(source),"-vn","-ac","2","-ar",str(model.samplerate),"-f","f32le","pipe:1"],capture_output=True,check=True,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    audio = np.frombuffer(result.stdout,dtype="<f4").reshape(-1,2).T.copy()
    wav = torch.from_numpy(audio)
    if not wav.shape[-1]:
        raise ValueError("비어 있는 음원입니다.")
    ref = wav.mean(0)
    mean,std = ref.mean(),ref.std().clamp_min(1e-8)
    normalized = (wav-mean)/std

    class Progress(tqdm):
        def display(self,*args,**kwargs):
            if self.total:
                report({"type":"progress","percent":round(self.n/self.total*100)})

    original_progress = apply.tqdm.tqdm
    apply.tqdm.tqdm = Progress
    try:
        device = "cuda" if torch.cuda.is_available() else "cpu"
        report({"type":"status","message":f"보컬 분리 중… · {'GPU' if device == 'cuda' else 'CPU'}"})
        try:
            with torch.inference_mode():
                stems = apply.apply_model(model,normalized[None],device=device,shifts=0,split=True,overlap=0.25,progress=True,num_workers=0)[0]
        except torch.cuda.OutOfMemoryError:
            model.cpu()
            torch.cuda.empty_cache()
            report({"type":"status","message":"GPU 메모리 부족 · CPU로 보컬 분리 중…"})
            with torch.inference_mode():
                stems = apply.apply_model(model,normalized[None],device="cpu",shifts=0,split=True,overlap=0.25,progress=True,num_workers=0)[0]
    finally:
        apply.tqdm.tqdm = original_progress
    vocals = (stems[model.sources.index("vocals")]*std+mean).cpu().numpy().T
    if vocals.shape != audio.T.shape or not np.isfinite(vocals).all():
        raise RuntimeError("분리 음원의 길이 또는 샘플이 올바르지 않습니다.")
    # Subtract before either stem is gain-normalized so the vocal is cancelled
    # at its original level and exactly the same decoded sample positions.
    instrumental = audio.T-vocals
    instrumental /= max(1.0,float(np.max(np.abs(instrumental)))/0.98)
    # One constant gain prevents clipping without moving or trimming any samples.
    peak = float(np.max(np.abs(vocals)))
    vocals /= max(1.0,peak/0.98)
    folder = cache_folder(source,root)
    folder.mkdir(parents=True,exist_ok=True)
    report({"type":"status","message":"보컬·MR 음원 저장 중…"})
    pending = folder/"vocals.pending.wav"
    destination = folder/"vocals.wav"
    if not cached:
        sf.write(str(pending),vocals,model.samplerate,subtype="PCM_24")
        pending.replace(destination)
    mr_pending = folder/"instrumental.pending.wav"
    sf.write(str(mr_pending),instrumental,model.samplerate,subtype="PCM_24")
    mr_path = folder/"instrumental.wav"
    mr_pending.replace(mr_path)
    metadata = {"version":VERSION,"size":destination.stat().st_size,"mr_size":mr_path.stat().st_size,"frames":len(vocals),"sample_rate":model.samplerate}
    temp = folder/"complete.tmp"
    temp.write_text(json.dumps(metadata),encoding="utf-8")
    temp.replace(folder/"complete.json")
    return destination


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source",required=True,type=Path)
    parser.add_argument("--cache-dir",required=True,type=Path)
    args = parser.parse_args()
    def report(event):
        print(json.dumps(event,ensure_ascii=True),flush=True)
    try:
        path = separate(args.source,args.cache_dir,report)
        report({"type":"complete","path":str(path.resolve())})
    except Exception as error:
        report({"type":"error","message":f"보컬 분리 실패: {type(error).__name__}: {error}"[:500]})
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
