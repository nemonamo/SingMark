# Build with: .venv\Scripts\python.exe -m PyInstaller --noconfirm SingMark.spec
from pathlib import Path
import shutil
from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

root = Path(SPECPATH)
datas = [(str(root/'assets'),'assets'),(str(root/'THIRD_PARTY_NOTICES.md'),'.')]
datas += collect_data_files('demucs')
for package in ('demucs','dora-search','julius','omegaconf','yt-dlp','yt-dlp-ejs'):
    datas += copy_metadata(package)
binaries = []
for name in ('ffmpeg','ffprobe'):
    path = shutil.which(name) or str(Path('C:/ffmpeg/bin')/(name+'.exe'))
    if not Path(path).is_file():
        raise RuntimeError(f'{name} is required for this build')
    binaries.append((path,'bin'))
node = shutil.which('node')
if node:
    binaries.append((node,'bin'))
a = Analysis([str(root/'desktop_entry.py')],pathex=[str(root)],binaries=binaries,datas=datas,
    hiddenimports=collect_submodules('demucs')+['torchaudio','soundfile','yt_dlp_ejs'],
    excludes=['tkinter','matplotlib','IPython','pytest','tensorboard'],
    module_collection_mode={'demucs':'pyz+py','julius':'pyz+py'},noarchive=False)
pyz = PYZ(a.pure)
gui = EXE(pyz,a.scripts,[],exclude_binaries=True,name='SingMark',debug=False,
    bootloader_ignore_signals=False,strip=False,upx=False,console=False,icon=str(root/'assets/singmark.ico'))
worker = EXE(pyz,a.scripts,[],exclude_binaries=True,name='SingMark-worker',debug=False,
    bootloader_ignore_signals=False,strip=False,upx=False,console=True,icon=str(root/'assets/singmark.ico'))
coll = COLLECT(gui,worker,a.binaries,a.datas,strip=False,upx=False,name='SingMark')
