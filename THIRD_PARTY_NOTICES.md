# Third-party software

SingMark imports third-party packages; their licenses remain separate from the license of SingMark's own code. This source repository does not vendor their code, executables, fonts, or model weights. Installations may contain additional transitive dependencies and notices.

| Component | Upstream licensing / notice | Use |
|---|---|---|
| PySide6 / Qt | [LGPLv3 / GPLv3 or commercial](https://doc.qt.io/qtforpython-6/commercial/index.html) | Desktop widgets and multimedia |
| yt-dlp | [Unlicense source; packaged builds have additional terms](https://github.com/yt-dlp/yt-dlp#license) | Optional URL import |
| Demucs | [MIT](https://github.com/facebookresearch/demucs/blob/main/LICENSE) | Local vocal separation |
| PyTorch / torchaudio | [PyTorch notices](https://github.com/pytorch/pytorch/blob/main/LICENSE), [torchaudio license](https://github.com/pytorch/audio/blob/main/LICENSE) | Separation runtime |
| NumPy | [BSD-3-Clause](https://github.com/numpy/numpy/blob/main/LICENSE.txt) | Audio array processing |
| SoundFile / libsndfile | [SoundFile license](https://github.com/bastibe/python-soundfile/blob/master/LICENSE), [libsndfile licensing](https://libsndfile.github.io/libsndfile/) | Audio file output |
| FFmpeg | [LGPL/GPL depending on build configuration](https://ffmpeg.org/legal.html) | External waveform analysis and decoding |

## Executable redistribution

This repository is a source distribution, not a claim that bundled executables are license-compliant. Before distributing an installer, audit the exact Qt, FFmpeg, runtime, and model artifacts included. Supply required notices and license texts, meet applicable corresponding-source obligations, and preserve the user's rights to replace/relink LGPL libraries and debug their modifications. See [Qt's LGPL obligations](https://www.qt.io/development/open-source-lgpl-obligations).

Model downloads happen separately at runtime. Consult the model provider's applicable terms before redistributing model files. Music, lyrics, translations, artist names, and third-party content are not relicensed by SingMark.
