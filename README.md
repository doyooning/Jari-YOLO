# 자리YOLO · YOLO 분석 영상 기반 카페 테이블 상태 서비스

Colab에서 커스텀 YOLOv5로 분석한 카페 영상의 **바운딩 박스 결과 영상 + 프레임별 탐지 JSON**을 받아,
테이블 ROI에 객체를 배정하고 이용 상태를 판단해 Next.js 화면에 보여주는 MVP다.

```text
원본 영상
 → Colab YOLO 분석 (기존 코드 그대로)
 → 바운딩 박스 결과 영상 + 탐지 결과 JSON
 → FastAPI에서 ROI 매핑 및 상태 판단
 → Next.js에서 영상과 테이블 상태 표시
```

FastAPI는 **YOLO / PyTorch / CUDA를 사용하지 않는다.** 추론은 전부 Colab에서 끝난다.

---

## 1. 디렉토리 구조

```text
jari-yolo/
├── backend/
│   ├── app/
│   │   ├── main.py                     FastAPI 진입점, CORS, /api/health
│   │   ├── api/sources.py              4개 API 엔드포인트
│   │   ├── core/config.py              sources.json / settings.json 로더
│   │   ├── models/schemas.py           탐지 JSON 스키마 + 응답 스키마
│   │   └── services/
│   │       ├── geometry.py             다각형 내부 판정 / 겹침 면적
│   │       ├── detection_loader.py     탐지 JSON 로딩 및 검증
│   │       ├── table_mapper.py         객체 → 테이블 ROI 배정
│   │       ├── state_engine.py         상태 판단 규칙 + 투표 보정
│   │       ├── timeline_builder.py     시점별 상태 타임라인 생성
│   │       └── asset_store.py          영상/JSON 파일 저장소
│   ├── config/
│   │   ├── sources.json                ★ 카메라별 테이블 ROI 좌표
│   │   └── settings.json               ★ 상태 판단 / 보정 파라미터
│   ├── data/uploads/{sourceId}/        등록된 영상·탐지 JSON
│   └── scripts/
│       ├── make_sample_detections.py   데모용 샘플 탐지 JSON 생성
│       ├── register_assets.py          영상/JSON 등록 헬퍼
│       ├── export_static.py            Vercel 배포용 정적 데이터 내보내기
│       └── selftest.py                 핵심 로직 자체 점검
├── colab/
│   └── export_detections.py            Colab에 추가할 탐지 JSON 저장 코드
└── frontend/
    └── src/
        ├── app/page.tsx                메인 화면
        ├── components/
        │   ├── SourceTabs.tsx          카메라 탭
        │   ├── AnalysisVideoPlayer.tsx 분석 영상 플레이어
        │   └── TableStatusCard.tsx     테이블 상태 카드
        ├── lib/api.ts                  API 호출 + 재생 위치 → 샘플 선택
        └── types/analysis.ts           타입 정의
```

카메라 구성은 다음과 같이 고정되어 있다. 영상 간 시간 동기화는 구현하지 않는다.

| 카메라 | 담당 테이블 | 사용 영상 | 해상도 | 길이 | 카메라 고정 |
| --- | --- | --- | --- | --- | --- |
| 카메라 A (`camera-a`) | 1번(안쪽), 2번(앞쪽) | `dataset/camera_a.mp4` (test1) | 1088×1920 | 78.7초 / 2362프레임 | ✅ 완전 고정 |
| 카메라 B (`camera-b`) | 3번(안쪽), 4번(앞쪽) | `dataset/camera_b.mp4` (test2) | 1088×1920 | 30.0초 / 899프레임 | ✅ 완전 고정 |

2026-08-01 재학습 결과물 기준이다. 두 영상 모두 배경 이동량을 블록 매칭으로 측정한 결과
**전 구간 (0,0)px** 으로 완전히 고정되어 있다. 그래서 카메라마다 테이블 2개씩,
전체 4개 구성으로 되돌렸다.

```text
카메라 A  t=2 기준 → t=10,20,30,40,50,60,70,78 전부 이동 (0, 0) px
카메라 B  t=2 기준 → t=6,10,14,18,22,26,29    전부 이동 (0, 0) px
```

> **두 영상은 같은 카페 자리를 각각 촬영한 것이다.** 화면 구도가 거의 같아서
> 카메라 A/B의 ROI 좌표도 서로 비슷하다. 물리적으로는 같은 테이블 2개지만
> 데모에서는 서로 다른 구역으로 취급한다.

**해상도가 1088×1920 이다.** 원본은 1080이지만 YOLO 가 stride 32 배수로 맞추면서
가로가 8px 늘어났다. `sources.json` 의 `width`/`height` 도 1088로 맞춰 두었다.
탐지 JSON과 2% 넘게 어긋나면 해당 카메라 전체가 `판단 불가` 로 표시된다.

영상 정보는 다음 스크립트로 확인할 수 있다(ffmpeg·opencv 불필요, MP4 박스 직접 파싱).

```bash
.venv/Scripts/python.exe scripts/probe_video.py "영상경로.mp4"
```

---

## 2. 실행 방법

### 백엔드

```bash
cd backend
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8000
```

macOS/Linux는 `.venv/bin/python`을 쓴다.

실제 Colab 결과가 아직 없다면 데모용 샘플 탐지 JSON을 만들 수 있다.

```bash
.venv/Scripts/python.exe scripts/make_sample_detections.py
```

핵심 로직 점검:

```bash
.venv/Scripts/python.exe scripts/selftest.py
```

### 프론트엔드

```bash
cd frontend
npm install
npm run dev
```

`http://localhost:3100` 에서 확인한다. `.env.local` 은 이미 다음처럼 설정되어 있다.

```text
NEXT_PUBLIC_API_URL=http://localhost:8000
```

이 값이 **비어 있으면** 프론트는 `public/static/` 의 미리 내보낸 JSON을 읽는다(Vercel 배포용).

---

## 3. 영상과 탐지 JSON 등록 방법

### 3-1. Colab에서 탐지 JSON 뽑기

대상 노트북: [yolov5 test](https://colab.research.google.com/drive/1dYKHmCDLF8isAChIXto-NwhuOyrHZGcH)

현재 추론 설정은 `--img 640 --conf 0.4` 다.

여기에 **`--save-txt --save-conf --name` 만 추가**한다. 추론 코드는 손대지 않고,
바운딩 박스 결과 영상도 지금까지와 동일하게 나온다.

```bash
%cd /content/yolov5/
!python detect.py --weights runs/train/yolov5s_results/weights/best.pt \
    --img 640 --conf 0.4 \
    --source ../test/camera_a.mp4 \
    --save-txt --save-conf --name camera_a
```

- `--img 640` / `--conf 0.4` 는 기존 값을 그대로 쓴다.
- `--img` 값은 **서비스 쪽 좌표 계산에 영향을 주지 않는다.** `detect.py` 는 추론 후
  바운딩 박스를 원본 프레임 크기로 되돌려서 저장하고, `--save-txt` 라벨도 원본 기준
  정규화 좌표(0~1)다. 따라서 `sources.json` 의 ROI 좌표는 `--img` 와 무관하게
  **결과 영상 해상도(1088×1920)** 기준으로 찍으면 된다.
- 백엔드 `settings.json` 의 `minConfidence` 도 0.4로 맞춰 두었다. 기준을 더
  **엄격하게** 하고 싶을 때만 그 값을 올리면 되고, 0.4보다 낮추는 건 여기서 이미
  걸러졌으므로 효과가 없다.
- `--name camera_a` 를 주면 결과가 `exp`, `exp2` … 대신
  `runs/detect/camera_a/` 로 고정된다.

그 다음 `colab/export_detections.py` 를 Colab에 올리고 라벨을 JSON으로 변환한다.

```bash
!python /content/export_detections.py \
    --labels-dir runs/detect/camera_a/labels \
    --source-id camera-a \
    --video runs/detect/camera_a/camera_a.mp4 \
    --out /content/camera_a.detections.json
```

카메라 B는 `--source ../test/camera_b.mp4`, `--name camera_b`,
`--source-id camera-b` 로 같은 과정을 반복한다.

`--video` 는 **반드시 넘긴다.** 해상도·fps뿐 아니라 **총 프레임 수**를 읽는 데 쓰인다.
`detect.py` 는 탐지가 0건인 프레임에 대해서는 라벨 파일을 아예 만들지 않기 때문에,
총 프레임 수를 모르면 "아무도 없는 구간"이 타임라인에서 통째로 빠지고
테이블이 `이용 가능` 으로 넘어가지 못한다. 변환기가 이 구간을 빈 프레임으로 채워 준다.

#### 클래스 순서 (확인 완료)

노트북의 `%cat data.yaml` 출력과 대조했고, 코드 기본값과 일치한다.

```yaml
nc: 6
names: ['person', 'bag', 'laptop', 'book', 'cup', 'dish']
```

이미 `plate` 가 아닌 `dish` 로 학습되어 있다. 데이터셋을 다시 학습해 순서가 바뀌면
`colab/export_detections.py` 의 `CLASS_NAMES` 도 같이 바꿔야 한다.

추론 루프를 직접 돌리는 경우에는 같은 파일의 `DetectionRecorder` 클래스를 쓰면 된다
(사용법은 파일 상단 주석 참고). 탐지는 약 0.5초마다 저장한다.

### 3-1-1. 결과 영상 코덱 변환 (필수)

`detect.py` 는 mp4 컨테이너로 저장하지만 코덱이 **mp4v(MPEG-4 Part 2)** 라
Chrome에서 재생되지 않는다. H.264로 한 번 변환해야 화면에 나온다.

```bash
!ffmpeg -y -i runs/detect/camera_a/camera_a.mp4 \
    -vcodec libx264 -pix_fmt yuv420p -movflags +faststart \
    /content/camera_a_result.mp4
```

`-movflags +faststart` 는 스트리밍 시작을 빠르게 해 준다. Colab에는 ffmpeg이 기본 설치되어 있다.

### 3-2. 백엔드에 등록

방법 A — API 호출:

```bash
curl -X POST http://localhost:8000/api/sources/camera-a/assets \
  -F "annotatedVideo=@camera_a_result.mp4" \
  -F "detectionsJson=@camera_a.detections.json"
```

방법 B — 헬퍼 스크립트:

```bash
.venv/Scripts/python.exe scripts/register_assets.py camera-a \
  --video camera_a_result.mp4 \
  --detections camera_a.detections.json
```

방법 C — 파일을 그냥 복사:

```text
backend/data/uploads/camera-a/annotated.mp4
backend/data/uploads/camera-a/detections.json
```

카메라 B는 `camera-b` 로 같은 작업을 반복한다.

---

## 4. ROI 좌표 수정 위치

**`backend/config/sources.json`** 한 곳만 고치면 된다. 서버 재시작 없이 다음 요청부터 반영된다.

```json
{
  "sourceId": "camera-a",
  "width": 1088,
  "height": 1920,
  "tables": [
    {
      "tableId": 1,
      "name": "1번 테이블",
      "objectZone": [[400, 840], [655, 885], [658, 1055], [420, 1060]],
      "seatZone":   [[150, 700], [600, 750], [850, 900], [860, 1035],
                     [640, 1045], [600, 1180], [150, 1180]]
    }
  ]
}
```

- 좌표는 **결과 영상과 같은 해상도의 픽셀 좌표**다. `width`/`height` 를 실제 영상에 맞춰야 한다.
  탐지 JSON의 해상도와 2% 넘게 어긋나면 해당 카메라는 전부 `UNCERTAIN` 이 된다.
- 사각형이 아닌 **임의의 다각형**을 지원한다. 꼭짓점을 3개 이상 순서대로 나열하면 된다(오목 다각형도 가능).
- `objectZone` — 테이블 위 물건(`bag`, `laptop`, `book`, `cup`, `dish`)을 배정하는 영역.
  바운딩 박스 **중심점**이 이 영역 안에 있으면 그 테이블 객체로 본다.
- 물건이 어느 테이블의 `objectZone` 에도 안 들어가면 **`seatZone` 에서 한 번 더 찾는다.**
  가방·노트북은 테이블 위가 아니라 의자나 바닥에 두는 경우가 많아서, 이게 없으면
  "가방만 두고 자리 비움"이 `이용 가능` 으로 잘못 잡힌다. 판정 방식은 동일하게 중심점 기준이고,
  대상 클래스는 `settings.json` 의 `seatZoneObjectClasses` 로 정한다(빈 배열이면 이 동작 끔).
  `objectZone` 매칭이 항상 우선이라 테이블 위 물건의 배정 결과는 달라지지 않는다.
- `seatZone` — 그 테이블을 이용하는 `person` 을 배정하는 영역.
  사람 바운딩 박스와의 **겹침 비율**이 가장 큰 테이블 하나에만 배정하고,
  비율이 임계값(기본 0.15) 미만이면 어디에도 배정하지 않는다(지나가는 사람 제외).
- 두 영역을 비워 두면(`[]`) 그 테이블은 `UNCERTAIN` 으로 표시된다.

### 현재 들어가 있는 ROI

좌표는 **실제 탐지 결과에 맞춰** 잡았다. 두 카메라의 구도가 거의 같아서 같은 값을 쓴다.

- **objectZone** — 테이블 상판만 덮으면 안 된다. 테이블을 거의 정면에서 보는 각도라
  상판이 얇게 나오는 반면, 물건의 바운딩 박스 **중심점은 상판보다 20~120px 위**에 찍힌다.
  그래서 상판 위쪽 공간까지 포함하도록 그렸다.
- **안쪽 / 앞쪽 테이블의 경계는 x≈657** 이다. 실제 탐지 좌표에서 다음이 확인됐다.

  ```text
  안쪽 테이블 물건(laptop) 중심 x 최대 638
  앞쪽 테이블 물건(cup)    중심 x 최소 676
  ```

  처음에 앞쪽 objectZone 왼쪽 변을 x≈683 에 두었더니 `cup` 60건이 **3~7px 차이로 전부
  누락**됐다. 지금은 경계를 657 로 옮겨 양쪽 다 20px 가까운 여유를 둔 상태다.
- **seatZone — 사람은 "박스 크기"로 앞뒤 테이블을 가른다.**
  두 테이블은 같은 벤치를 앞뒤로 공유해서 x 좌표만으로는 갈리지 않는다.
  대신 앞쪽 테이블에 앉으면 카메라에 가까워 박스가 훨씬 크게 잡힌다.

  ```text
  안쪽 착석  박스 약 110x150,  윗변 y ≥ 774
  앞쪽 착석  박스 약 180x230,  윗변 y ≤ 754
  ```

  그래서 안쪽 seatZone 은 아래쪽(y 750~1180), 앞쪽 seatZone 은 위쪽(y 700~980)에 둔다.
  키 큰 박스는 위쪽 영역을 많이 덮고, 작은 박스는 아래쪽만 덮는다.
  실제 영상에서 겹침 비율이 **안쪽 착석 1.00 vs 0.33~0.85 / 앞쪽 착석 0.94~1.00 vs 0.09~0.63**
  으로 갈려서 모든 착석 구간이 의도대로 배정된다.
- 안쪽 seatZone 은 여기에 더해 **오른쪽 의자까지 이어 붙였다.** 그 의자에 가방이 놓여 있는데
  화면상 앞쪽 테이블 위쪽에 겹쳐 보여서, 그냥 두면 앞쪽 테이블 물건으로 잘못 잡힌다.
  이어 붙이는 통로는 **y ≥ 975** 로 낮게 둬서 앞쪽 착석자(박스 아랫변 y ≤ 957)와 겹치지 않게 했다.
- 창밖으로 보이는 사람(박스 윗변 y 449~636)은 어느 seatZone 에도 안 들어가 정상적으로 무시된다.
  앞쪽 seatZone 윗변을 y=700 으로 잡은 것이 이 겹침을 임계값(0.15) 아래로 누르기 위한 값이다.
- **앞쪽 테이블 objectZone 윗변은 y≈1038** 이다. 실측 분포의 가운데를 잡은 값이다.

  ```text
  의자 위 가방   중심 y 978 ~ 1023
  상판 위 물건   중심 y 1053 ~ 1114  (cup / dish / book)
  ```

  이 경계를 y=930 근처에 두었을 때는 가방 111건이 전부 앞쪽 테이블로 잘못 배정됐다.

ROI 가 실제로 어디에 그려지는지는 다음 스크립트로 확인한다.
프레임 위에 두 영역과 탐지 객체 중심점을 함께 그려 준다.

```bash
.venv/Scripts/python.exe scripts/render_roi_overlay.py camera-b --times 5 20
```

결과는 `backend/data/processed/roi_check/` 에 PNG로 저장된다.

### ROI 좌표 찍는 도구

좌표를 손으로 읽지 말고 전용 도구를 쓴다. 프론트 dev 서버를 띄운 뒤 접속한다.

```text
http://localhost:3100/roi-picker.html
```

1. 분석할 영상 파일을 연다 (원본이든 결과 영상이든 해상도만 같으면 된다).
2. 카메라와 영역(`1번 테이블 · objectZone` 등)을 고른다.
3. 영상 위를 클릭해 다각형 꼭짓점을 순서대로 찍는다. 화면에 겹쳐 그려진다.
4. 아래 출력된 JSON 블록을 복사해 `sources.json` 의 해당 카메라 블록과 통째로 바꾼다.

클릭 좌표는 표시 크기와 무관하게 **영상 원본 픽셀 좌표**로 변환되므로,
창 크기를 줄여서 찍어도 결과는 같다. 브라우저 안에서만 동작하고 영상을 업로드하지 않는다.

좌표를 눈금과 함께 확인하거나 이미 넣은 ROI가 맞는지 겹쳐 보려면
`frontend/public/tmp/frames.html` 을 쓴다. 영상을 `frontend/public/tmp/` 에 복사한 뒤
쿼리 파라미터로 프레임·확대영역·격자·ROI를 지정한다.

```text
http://localhost:3100/tmp/frames.html?src=cam-b.mp4&t=2,30&cx=200&cy=1020&cw=880&ch=420&h=420&grid=50
```

`roi=` 에 `[{"label":"T3","color":"#fbbf24","points":[[266,1062],...]}]` 를 URL 인코딩해 붙이면
해당 다각형을 영상 위에 겹쳐 그린다. (이 README의 카메라 B 좌표도 이렇게 맞췄다.)

`seatZone` 은 테이블끼리 **겹치지 않게** 그리는 게 중요하다. 겹치면 옆 테이블 사람이
잘못 배정될 수 있다(겹침 비율이 더 큰 쪽 하나에만 배정되긴 한다).

---

## 5. 상태 판단 규칙 수정 위치

### 규칙 자체 (우선순위 로직)

**`backend/app/services/state_engine.py`** 의 `determine_status()`.

```python
def determine_status(class_names, settings) -> str:
    if names & set(settings.occupiedClasses):    # 1순위
        return "OCCUPIED"
    if names & set(settings.belongingsClasses):  # 2순위
        return "BELONGINGS_ONLY"
    return "AVAILABLE"                            # 3순위
```

### 규칙에 들어가는 값

**`backend/config/settings.json`** 에서 코드 수정 없이 바꾼다.

| 항목 | 기본값 | 의미 |
| --- | --- | --- |
| `occupiedClasses` | `["person","cup","dish"]` | 하나라도 있으면 `OCCUPIED` |
| `belongingsClasses` | `["bag","laptop","book"]` | 위가 없고 이게 있으면 `BELONGINGS_ONLY` |
| `seatZoneObjectClasses` | `["bag","laptop","book","cup","dish"]` | `objectZone` 에서 못 찾았을 때 `seatZone` 까지 뒤져 볼 물건. `[]` 면 끔 |
| `minConfidence` | `0.4` | 이 값 미만의 탐지는 버린다 (Colab `--conf 0.4` 와 동일) |
| `personOverlapThreshold` | `0.15` | 사람 배정 최소 겹침 비율 |
| `voting.windowSize` | `5` | 최근 몇 개의 탐지 결과를 볼지 |
| `voting.minVotes.OCCUPIED` | `3` | 5개 중 3회 이상이면 전환 |
| `voting.minVotes.BELONGINGS_ONLY` | `3` | 5개 중 3회 이상이면 전환 |
| `voting.minVotes.AVAILABLE` | `4` | 5개 중 4회 이상이어야 전환 (보수적) |
| `resolutionTolerance` | `0.02` | 해상도 불일치 허용 비율 |
| `classLabels` | 한글 표기 | 화면에 보여줄 객체 이름 |

컵·접시가 `OCCUPIED` 인 이유: 이 카페는 퇴장할 때 컵과 접시를 1층 반납 장소로 가져간다.
테이블에 남아 있다면 아직 이용 중인 자리로 본다.

### 상태 4종

| 코드 | 한글 표시 | 조건 |
| --- | --- | --- |
| `OCCUPIED` | 이용 중 | `person` 또는 `cup` 또는 `dish` |
| `BELONGINGS_ONLY` | 소지품만 있음 | 위가 없고 `bag`/`laptop`/`book` |
| `AVAILABLE` | 이용 가능 | 배정된 객체 없음 |
| `UNCERTAIN` | 판단 불가 | 탐지 JSON 없음/파손, 해상도 불일치, ROI 미설정, 스키마 오류 |

### 순간 탐지 오류 보정

한 번의 탐지 결과로 상태를 바로 바꾸지 않는다. 최근 5개 결과의 투표로 결정하며,
`AVAILABLE` 로 가는 전환만 임계값을 4로 높여 보수적으로 처리한다.

```text
OCCUPIED, OCCUPIED, AVAILABLE, OCCUPIED, AVAILABLE  →  최종 OCCUPIED
```

영상 도입부(창이 아직 5개로 차기 전)에는 임계값을 현재 샘플 수까지만 요구한다.
그렇지 않으면 첫 몇 초가 항상 `판단 불가` 로 보이기 때문이다.

화면에서는 보정으로 상태가 바뀐 카드에
"이 시점 탐지만 보면 ○○, 최근 결과 투표로 보정됨" 이라고 표시된다.

---

## 6. API

| 메서드 | 경로 | 설명 |
| --- | --- | --- |
| `GET` | `/api/sources` | 카메라 목록, 담당 테이블, 영상/JSON 등록 여부 |
| `POST` | `/api/sources/{sourceId}/assets` | `annotatedVideo`, `detectionsJson` 업로드 |
| `GET` | `/api/sources/{sourceId}/video` | 분석 영상 스트리밍 (Range 지원 → 탐색 가능) |
| `GET` | `/api/sources/{sourceId}/timeline` | 시점별 테이블 상태 타임라인 |
| `GET` | `/api/health` | 상태 확인 |

프론트는 `<video>` 의 `currentTime` 에 **가장 가까운 이전 샘플**을 골라 표시한다
(`frontend/src/lib/api.ts` 의 `sampleAt()`). 영상 간 시간 동기화는 하지 않는다.

---

## 7. Vercel 배포

Vercel에는 Next.js 프론트만 올린다. FastAPI는 배포하지 않고, 결과를 미리 구워서 함께 올린다.

```bash
# 1) 백엔드 로직을 한 번 실행해 정적 데이터 생성
cd backend
.venv/Scripts/python.exe scripts/export_static.py
```

`frontend/public/static/` 에 다음이 생성된다.

```text
sources.json
camera-a.timeline.json
camera-b.timeline.json
camera-a.mp4          (등록된 분석 영상이 있을 때)
camera-b.mp4
```

```bash
# 2) Vercel 배포
cd frontend
npx vercel --prod
```

- Vercel 프로젝트의 **Root Directory 를 `frontend`** 로 지정한다.
- 환경변수 `NEXT_PUBLIC_API_URL` 은 **설정하지 않는다**(비어 있어야 정적 모드로 동작).
- 영상 파일은 기본적으로 `.gitignore` 에 걸려 있다. 배포본에 영상을 포함하려면
  `frontend/public/static/*.mp4` 규칙을 지우고 커밋한다.
  Vercel 저장소 특성상 영상은 **짧고 가볍게(수십 MB 이하)** 만드는 걸 권한다.
- ROI나 상태 규칙을 바꾼 뒤에는 `export_static.py` 를 **다시 실행**해야 배포본에 반영된다.

### 7-1. 배포된 프론트 + 로컬 백엔드로 붙이기

발표할 때 내 노트북에서 백엔드를 띄우고, 화면은 Vercel 주소로 보여 주는 방식이다.

```bash
# 1) 로컬에서 백엔드 실행
cd backend
.venv/Scripts/python.exe -m uvicorn app.main:app --port 8000
```

```text
# 2) 배포 주소에 ?api= 를 붙여서 접속
https://<배포주소>/?api=http://localhost:8000
```

한 번 접속하면 주소가 브라우저에 저장돼서, 이후에는 쿼리 없이 접속해도 계속 로컬 백엔드를 본다.
헤더에 `라이브 API · http://localhost:8000` 이라고 표시된다.

정적 모드로 되돌리려면:

```text
https://<배포주소>/?api=
```

**`NEXT_PUBLIC_API_URL` 로는 이걸 할 수 없다.** `NEXT_PUBLIC_*` 는 빌드 시점에 번들에 박히기
때문에, Vercel 환경변수를 바꾸면 재배포해야 하고 그 빌드는 항상 그 주소만 본다.
`?api=` 는 재배포 없이 런타임에 바꾸려고 넣은 장치다.

주의할 점:

- **브라우저 제약** — https 페이지에서 http 를 호출하는 형태다. `localhost` / `127.0.0.1` 은
  예외로 허용되어 **Chrome · Edge · Firefox 에서는 동작하지만, Safari 는 차단한다.**
  발표는 Chrome 계열로 하는 게 안전하다.
- **내 컴퓨터에서만 보인다** — `localhost` 는 접속한 사람의 컴퓨터를 가리킨다.
  다른 사람이 같은 링크로 들어오면 백엔드에 연결되지 않고 에러가 뜬다.
  청중도 같이 봐야 한다면 아래 터널 방식을 쓴다.
- CORS 는 이미 전체 허용(`allow_origins=["*"]`)이라 따로 설정할 게 없다.

### 7-2. 다른 사람도 볼 수 있게 하려면 (터널)

로컬 백엔드를 임시 https 주소로 노출한다. Safari 문제도 같이 해결된다.

```bash
# cloudflared 예시 — 설치 후
cloudflared tunnel --url http://localhost:8000
# → https://xxxx-yyyy.trycloudflare.com 같은 주소가 발급된다
```

```text
https://<배포주소>/?api=https://xxxx-yyyy.trycloudflare.com
```

발급 주소는 실행할 때마다 바뀌므로 발표 직전에 한 번 갱신해 주면 된다.

### 7-3. 백엔드를 아예 배포하려면

Render/Railway 등에 `backend` 를 올리고 Vercel 환경변수에
`NEXT_PUBLIC_API_URL=https://<백엔드주소>` 를 넣은 뒤 재배포하면 기본값이 라이브 API 모드가 된다.

### 어느 방식을 쓸까

| 상황 | 방식 |
| --- | --- |
| 그냥 화면만 보여 주면 됨 | **정적 모드** (지금 배포된 상태 그대로, 백엔드 불필요) |
| 내 노트북에서 시연, 청중은 화면만 봄 | **7-1 로컬 백엔드 + `?api=localhost`** |
| 청중이 각자 링크로 들어옴 | **7-2 터널** 또는 정적 모드 |

정적 모드에도 영상과 타임라인이 모두 들어 있어서 화면상 결과는 라이브 API 모드와 같다.
차이는 ROI/설정을 바꿨을 때 즉시 반영되는지 여부뿐이다.

---

## 8. 직접 확인해야 할 항목

1. **영상 코덱 변환 (매번 걸린다)** — `detect.py` 출력은 mp4 컨테이너 + **mp4v 코덱**이라
   브라우저에서 재생되지 않는다(`DEMUXER_ERROR_NO_SUPPORTED_STREAMS`).
   3-1-1의 ffmpeg H.264 변환을 반드시 거쳐야 한다. 덤으로 용량도 크게 줄어든다
   (71MB → 18MB, 30MB → 7MB).
2. **ROI 경계 여유** — 물건 중심점이 경계에서 몇 px 차이로 빠지면 통째로 누락된다.
   실제로 `cup` 60건이 3~7px 차이로 전부 빠진 적이 있다. 카메라 위치나 테이블 배치가
   바뀌면 `render_roi_overlay.py` 로 다시 확인한다.
3. **앞쪽 테이블 왼쪽 영역** — 앞쪽 테이블은 왼쪽 절반(x 552~657)이 안쪽 테이블 영역과
   가까워서, 그 자리에 물건을 두면 안쪽 테이블로 배정될 수 있다.
   지금 영상에서는 물건이 전부 오른쪽(x≥676)에 있어 문제되지 않는다.
4. **`--video` 인자** — 탐지 JSON 변환할 때 빼먹으면 빈 구간이 타임라인에서 사라져
   테이블이 `이용 가능` 으로 넘어가지 않는다.
5. **`dish` 신뢰도** — 재학습 후에도 `dish` 평균 confidence 가 0.52(카메라 A) / 0.68(B)로
   다른 클래스(0.7~0.86)보다 낮다. 접시 학습 데이터를 더 넣으면 안정적이다.
6. **샘플 데이터** — `make_sample_detections.py` 로 만드는 가짜 JSON은 데모 연습용이다.
   지금은 실제 결과로 덮여 있으니 발표 전에 다시 실행하지 않는다.
