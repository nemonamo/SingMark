# SingMark 데스크톱 구조

## 실행

Windows에서 Python 3.10과 FFmpeg를 준비하고 소스 폴더에서 실행합니다.

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

두 번째 실행부터는 Start-Practice.cmd로 열 수 있습니다. [Windows 빌드](BUILD_WINDOWS.md)와 [사용 설명서](USER_GUIDE.md)를 참고하세요.

## 파일 구조

```text
SingMark/
├── app.py                     창과 공개 명령, Qt 신호 연결
├── desktop_entry.py           Windows 시작점, 작업 프로세스 분기
├── runtime_paths.py           원본 실행과 패키지 실행의 경로 처리
├── SingMark.spec              Windows 실행 파일 조립
├── Start-Practice.cmd
├── requirements.txt
├── singmark/
│   ├── __init__.py
│   ├── design.py              테마, 글자 크기, 여백, 곡률, 그림자, 포커스
│   ├── workspace.py           Workspace, Score, Notebook, Library, Transport
│   ├── controls.py            공통 위젯, 구간 행 렌더러, 파형 캐시
│   ├── icons.py               벡터 아이콘과 보컬 기호 버튼
│   ├── dialogs.py             구간 편집과 가사 가져오기
│   ├── presenter.py           프로젝트 상태를 화면에 반영
│   ├── session.py             시간 변경 계획, 실행 취소, 구간 검색
│   ├── audio.py               재생 시계, 소스 전환, 페이드, 반복
│   ├── jobs.py                별도 프로세스의 제한 시간 관리
│   └── storage.py             파일 크기 제한, JSON 입출력, 원자적 교체
├── practice.py                프로젝트 v1 모델과 가사·마킹 규칙
├── note_data.py               자유 노트 데이터 검증
├── free_notes.py              펜, 도형, 텍스트, 지우기
├── vocal_widgets.py           기호와 실제 가사 위치 연결
├── segment_list.py            구간 사이 삽입 위치
├── themes.py                  이전 테마 함수 호환용
├── waveform.py                파형 분석
├── vocal_loader.py            분리 작업 요청과 취소
├── vocal_separation.py        Demucs 분석과 결과 캐시
├── youtube_dialog.py          외부 음원 가져오기 창
├── youtube_audio.py           외부 음원 작업 프로세스
├── assets/                    앱 아이콘과 벡터 원본
├── tests/                     모델, 화면, 재생과 작업 수명 검증
├── tools/                     패키지 점검, 아이콘 생성, 공개 화면 캡처
└── docs/                      사용법, 배포, 콘텐츠 안내와 예시 화면
```

## 상태와 데이터 흐름

- 창 너비가 1,010 논리 픽셀 미만이면 목록과 가사를 번갈아 표시합니다. 상단의 파형과 재생 도구는 두 화면에서 함께 사용합니다. 연습 파일이 없으면 가사 붙여넣기와 직접 입력을 먼저 보여줍니다.
- 파형에서 경계를 끌 때는 Timeline이 임시 범위를 표시합니다. 마우스를 놓으면 trim_waveform이 기존 시간 입력과 같은 검증과 실행 취소 경로로 한 번만 전달합니다. Esc는 임시 범위만 비웁니다.
- 원곡, 보컬, MR 버튼은 기존 트랙 선택 모델에 연결됩니다. 보컬과 MR은 해당 파일을 사용할 수 있을 때 활성화됩니다. 집중 모드에서는 프로젝트의 발음 표시 설정과 필기 데이터를 유지하며 편집 패널을 감춥니다.
- 시간 변경은 대상 구간과 뒤 구간의 변경값을 전부 검증한 후 반영합니다. 첫 구간이 0~10초에서 0~40초로 바뀌면 10~20초와 20~30초 구간은 각각 40~50초와 50~60초가 됩니다. 변경된 시간만 최대 100회 기록하므로 실행 취소 시 나중에 수정한 가사와 필기는 유지됩니다.
- 가사 전환 시 정렬된 구간은 이진 검색합니다. 겹치거나 순서가 바뀐 기존 파일은 목록 순서대로 검색합니다. 재생 위치만 바뀌면 파형 배경을 재사용합니다. 본문 수정은 해당 목록 행에 반영합니다.
- 원곡·보컬·반주 전환은 선택 시점과 재생 여부를 기억합니다. 오디오 로딩은 20초, 파형은 120초, 외부 음원은 5분, 보컬 분리는 30분으로 제한합니다. 실패하면 다른 파일을 선택하거나 같은 작업을 다시 실행할 수 있습니다.
- 편집 후 350ms 동안 추가 입력이 없으면 자동 저장합니다. 같은 폴더의 임시 파일을 동기화한 다음 대상 경로를 교체합니다. 저장 실패 시 기존 파일을 보존하고 다른 경로로 저장하도록 안내합니다.
- 원본 실행은 프로젝트의 .local, 패키지는 실행 파일 옆의 .local을 사용합니다. SINGMARK_DATA_DIR로 분리할 수 있습니다. 연습 JSON에는 음원의 경로가 들어가므로 컴퓨터를 옮길 때 음원도 함께 옮겨야 합니다.

## 검증

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe tools/public_preview.py
```

tests/test_studio.py는 두 테마의 주요 글자 대비 4.5 대 1, 작은 창 전환, 파일 교체 실패 시 복구, 입력 한도, 비정렬 소절 검색과 보조 프로세스 시간 초과를 검증합니다. tools/frozen_smoke.py는 임시 WAV로 패키지의 실제 재생과 파형 계산, 아이콘, 보조 프로세스, 시간 이동과 실행 취소를 확인합니다.

## 호환성과 한계

연습 파일 버전은 1로 유지합니다. 기존 Project, Segment, VocalMark 및 PracticeWindow 진입점과 음원 작업 프로세스의 호출 규약을 유지합니다. 저장 파일은 10MB, 구간은 2,000개, 가사 한 줄은 50,000자까지 지원합니다. 추후 시간을 맞출 소절은 실제 곡 끝을 넘어갈 수 있으며 해당 소절은 시간을 조정한 뒤 재생합니다.

자동 저장의 직렬화와 디스크 동기화는 GUI 스레드에서 실행하므로 매우 큰 필기 파일이나 느린 저장 장치에서 입력이 잠시 지연될 수 있습니다. 대형 음원은 작업 프로세스에서 캐시를 확인합니다. 분리 모델의 첫 실행에는 모델 다운로드가 필요할 수 있습니다.
