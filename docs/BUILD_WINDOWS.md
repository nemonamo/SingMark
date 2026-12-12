# Windows 실행 파일 빌드

프로젝트의 Python 3.10 가상환경과 `requirements.txt` 의존성을 사용합니다. FFmpeg·ffprobe가 PATH 또는 `C:\ffmpeg\bin`에 있어야 합니다. Node.js가 설치되어 있으면 함께 포함합니다.

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller==6.22.3
.\.venv\Scripts\python.exe tools/make_icons.py
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --distpath .test-artifacts/studio-build SingMark.spec
```

결과는 `.test-artifacts\studio-build\SingMark\SingMark.exe`입니다. 이 폴더는 빌드할 때 초기화되므로 연습 파일을 두지 마세요. 검증 후 앱을 종료하고 `_internal`과 `SingMark-worker.exe`를 포함한 **폴더 내용 전체**를 실행용 폴더에 복사하세요. 기존 실행용 폴더의 `.local`과 연습 JSON은 보존하세요. GPU용 PyTorch가 설치된 환경에서는 CUDA 라이브러리 때문에 용량이 커집니다.

앱은 실행 파일 옆 `.local`에 개인 데이터를 저장하므로 쓰기 가능한 폴더에서 실행하세요. 원본 코드를 실행할 때는 기존 프로젝트 `.local`을 그대로 사용합니다. 테스트 시 `SINGMARK_DATA_DIR` 환경 변수로 저장 위치를 분리할 수 있습니다.

```powershell
.\.test-artifacts\studio-build\SingMark\SingMark-worker.exe --smoke-test .test-artifacts\frozen-smoke.json
```

이 검사는 임시 음원으로 Qt 재생·파형·아이콘·보조 프로세스 실행을 확인하며 사용자 세션을 변경하지 않습니다. 실제 보컬 분리 검증에는 별도 짧은 테스트 음원과 모델이 필요합니다.

이 빌드는 로컬 실행용이며 코드 서명이 포함되어 있지 않습니다. 외부에 실행 파일을 배포할 때는 포함한 Qt·FFmpeg·PyTorch 등 실제 바이너리의 라이선스 및 소스 제공 의무를 별도로 확인하세요. 개인 `.local` 데이터는 배포에 포함하지 마세요.
