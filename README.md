<div align="center">

<img src="docs/assets/banner.svg" alt="SingMark — Listen. Mark. Practice." width="100%">

# SingMark · 싱마크

**어디서 숨을 쉬고, 어느 음을 끌어올릴지 가사 위에 남겨 보세요.**

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![PySide6](https://img.shields.io/badge/Desktop-PySide6-6452BD)
![Windows](https://img.shields.io/badge/Tested_on-Windows-53498A)
![Local](https://img.shields.io/badge/Practice_data-Local_first-433B65)

[시작하기](#시작하기) · [사용 설명서](docs/USER_GUIDE.md) · [구조와 검증](docs/ARCHITECTURE.md) · [Windows 빌드](docs/BUILD_WINDOWS.md) · [콘텐츠와 저작권](docs/CONTENT_POLICY.md)

</div>

## 가사지에 적던 보컬 노트, 이제 재생 화면에서

SingMark는 노래를 소절별로 듣고 **발음·호흡·벤딩·강약을 가사에 기록하는 데스크톱 보컬 연습장**입니다. 파형에서 어려운 구간을 잡고 보컬만 들으며 숨표를 찍어 보세요. 준비가 되면 **MR**로 전환하고 **F11**을 눌러 가사를 크게 띄운 채 따라 부를 수 있습니다.

## 25초로 보는 SingMark

[![발음만 표시하고 숨표를 찍은 뒤 자유 노트에서 단어를 강조하고 파형을 조절해 반복하는 시연](https://raw.githubusercontent.com/nemonamo/SingMark/c53a7261804284a76b62d7e2339a3dddf39a9e82/docs/assets/SingMark.gif)](https://raw.githubusercontent.com/nemonamo/SingMark/c53a7261804284a76b62d7e2339a3dddf39a9e82/docs/assets/SingMark.mp4)

[한글 자막으로 시연 영상 보기 · MP4 · 1440×900](https://raw.githubusercontent.com/nemonamo/SingMark/c53a7261804284a76b62d7e2339a3dddf39a9e82/docs/assets/SingMark.mp4)

| 시간 | 연습 흐름 |
| --- | --- |
| 00:00 | 발음만 크게 띄우고 숨을 쉴 자리에 기호를 찍습니다. |
| 00:06 | 자유 노트에서 강조할 단어에 동그라미를 그립니다. |
| 00:11 | 파형의 끝점을 옮겨 연습할 소절의 길이를 맞춥니다. |
| 00:15 | 구간 반복을 켜고 재생한 뒤 F11로 가사를 크게 띄웁니다. |

<sub>직접 쓴 예시 가사와 합성 음원으로 실제 앱을 녹화했습니다. GIF와 MP4 모두 한글 자막이 들어간 무음 영상입니다.</sub>

<details>
<summary><strong>다크 모드 화면 보기</strong></summary>

![SingMark의 다크 모드 연습 화면](docs/assets/practice-dark.png)

</details>

<details>
<summary><strong>라이트 모드 화면 보기</strong></summary>

![SingMark 라이트 모드](docs/assets/practice-light.png)

</details>

## 연습에 필요한 것들을 한 화면에

| 기능 | 이렇게 사용해요 |
| --- | --- |
| **원어 · 발음 · 뜻** | 세 줄 가사를 붙여 넣고, 연습할 때는 발음만 크게 보세요. 앞뒤 소절도 함께 확인할 수 있어요. |
| **보컬 마킹** | 숨표, 벤딩, 비브라토, 두성, 강약을 색깔 있는 기호로 가사에 표시하세요. |
| **자유 노트** | 가사 위에 직접 그리고 글을 쓰세요. 우클릭한 채 지나가면 표시를 지울 수 있어요. |
| **집중 모드** | F11로 편집 도구를 숨기고 가사를 크게 보세요. |
| **구간과 파형** | 파형 위 보라색 구간의 양 끝을 드래그해 시간을 맞추세요. 소절을 클릭하면 그 위치부터 계속 재생해요. |
| **시간 맞추기** | 재생 위치를 유지한 채 수정할 소절을 선택하세요. ‘현재’ 버튼으로 시간을 적용하고 Ctrl+Z로 되돌릴 수 있어요. |
| **원곡 · 보컬 · MR** | 로컬 보컬 분리 후 보컬만 듣거나 반주로 연습하세요. 분리 품질은 곡에 따라 달라져요. |
| **속도 · 다크 모드** | 속도를 낮춰 발음을 익히고 편한 화면으로 연습하세요. |
| **로컬 저장** | 가사·시간·마킹·자유 노트를 JSON으로 저장하고 이어서 연습하세요. |

<details>
<summary><strong>자유 노트 화면 보기</strong></summary>

![자유 노트와 보컬 기호](docs/assets/free-notes-dark.png)

기호로 표시하기 어려운 뉘앙스는 선, 화살표, 동그라미와 텍스트로 남길 수 있습니다.

</details>

## 시작하기

현재 Windows에서 검증한 **Python 소스 실행판**입니다. 설치형 실행 파일은 제공하지 않습니다.

### 1. 준비

- **Python 3.10 또는 3.11** 권장. 고정된 PyTorch 의존성 때문에 최신 Python에서 설치되지 않을 수 있습니다.
- **FFmpeg**를 설치하고 `ffmpeg`와 `ffprobe`를 PATH에 추가하세요. 파형·보컬 분석에 사용합니다.

### 2. 설치와 실행

```powershell
git clone https://github.com/nemonamo/SingMark.git
cd SingMark
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

다음부터는 **`Start-Practice.cmd`를 더블클릭**하면 됩니다. 첫 보컬 분석에는 모델 다운로드가 필요하며 CPU에서는 시간이 걸릴 수 있습니다.

### 3. 첫 연습

1. 사용할 권한이 있는 음악 파일을 선택하거나 창에 끌어놓습니다.
2. **가사 붙여넣기**에 원어·발음·뜻 순으로 입력합니다.
3. **시간 맞추기**를 켜고 소절을 고른 뒤 시작·끝의 **현재**를 눌러 시간을 맞춥니다.
4. 숨표와 발성 기호를 표시하거나 **자유 노트**에 직접 메모합니다.
5. 필요한 구간만 **구간 반복**을 켜서 연습하고 **연습 저장**으로 보관합니다.

<details>
<summary>가사 입력 형식</summary>

원어 / 발음 / 뜻을 세 줄씩 적고 소절 사이에 빈 줄을 둡니다. 아래는 직접 만든 예시입니다.

```text
Let this quiet note begin
렛 디스 콰이엇 노트 비긴
이 조용한 음을 시작해

Draw a circle in the sound
드로 어 서클 인 더 사운드
소리 안에 동그라미를 그려
```

가져온 시간은 임시값입니다. 실제 노래를 들으며 맞춰 주세요. 발음과 번역은 사용자가 입력하며 자동 생성하지 않습니다.

</details>

## 데이터와 음원 저작권

**저장소에는 음악·실제 곡의 가사·개인 연습 파일을 배포하지 않습니다.** 음원과 분리된 보컬·MR, 가사와 마킹은 사용자 PC에 저장됩니다. 최초 모델 다운로드와 외부 음원 가져오기에는 인터넷이 필요하며, 클라우드 동기화 기능은 없습니다.

한국 저작권법에는 비영리의 개인적 이용 등을 위한 복제 예외가 있지만, 모든 다운로드·재배포가 자동으로 허용되는 것은 아닙니다. 콘텐츠 이용 권한과 해당 서비스 약관을 함께 확인하세요. [저작권법 제30조](https://www.law.go.kr/LSW/lsLinkCommonInfo.do?chrClsCd=010202&lsJoLnkSeq=1033063043)

공개 스크린샷이나 연습 파일을 공유할 때도 가사·번역·음원의 권리를 확인해 주세요. 자세한 배포 원칙은 [콘텐츠 안내](docs/CONTENT_POLICY.md)에 정리했습니다.

## 개발 및 한계

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

PySide6, Qt Multimedia, FFmpeg, Demucs 등을 사용합니다. 전체 의존성과 적용 조건은 [외부 소프트웨어 고지](THIRD_PARTY_NOTICES.md)를 확인하세요.

음정 채점·녹음·자동 가사 정렬은 제공하지 않습니다. 보컬 분리에 원곡 잔향이 남을 수 있으며 구간 탐색의 정밀도는 음원과 오디오 장치에 영향을 받습니다. 외부 음원 가져오기 검증 도구는 명시적으로 실행할 때만 네트워크에 접속합니다.

## 코드 공개 조건

현재 별도의 오픈소스 재사용 라이선스는 부여하지 않았습니다. GitHub에서 소스가 공개되어 있다는 사실만으로 자유로운 재배포·상업적 재사용이 허용되는 것은 아닙니다. 관련 법률과 GitHub 약관에 따른 권리는 별도이며, 그 밖의 이용은 저장소 소유자에게 문의해 주세요. 외부 라이브러리와 제3자 콘텐츠에는 각자의 조건이 적용됩니다.
