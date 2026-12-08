# model

사람 탐지 모델(YOLO26s, 클래스 1개 `person`)의 데이터 준비·학습·평가 코드. 엔진 쪽 사용법(모델 식별자, imgsz, 운영 conf)은 「사람 탐지 모델 인터페이스 명세서」가 기준이다.

- 이 폴더에는 **코드, 설정, 분할 목록(파일·지점 이름)만** 올린다. 이미지·라벨·영상은 AI Hub 약관상 재배포 금지라 포함하지 않으며, 각자 AI Hub에서 이용 신청 후 받는다.
- 학습 결과(`runs/`)와 가중치(`.pt`, `.onnx`)는 `.gitignore` 대상이다. 엔진에 쓸 가중치는 버전명과 함께 공유 드라이브에 올리고 아래 표에 기록한다.
- `data/`라는 이름의 폴더는 `.gitignore`에 걸려 커밋되지 않는다. 스크립트는 `scripts/`에 둔다.

## 폴더 구성

```
scripts/convert_night_ir_person.py   야간 IR 원본 → YOLO 변환·지점 단위 분할
scripts/make_split_manifest.py       이미 만든 야간 데이터셋에서 분할 목록(train/val/test.txt) 생성
scripts/prepare_day_cctv.py          주간 CCTV 영상 → 프레임 추출·YOLO 변환·지점 단위 분할
scripts/train_daynight.py            주·야간 통합 학습(v3)과 평가
scripts/analyze_recall_by_size.py    크기·자세·카메라별 Recall 분석
splits/night/split_cameras.csv       야간 지점 → split 배정 (v1·v2·v3 공통)
splits/night/excluded.txt            야간에서 손상으로 뺀 이미지 3장
splits/night/report.txt              야간 필터링·분할 통계
experiments/night_ir_v2_960/         v2 학습 설정(args.yaml)과 epoch별 기록(results.csv)
requirements.txt                     의존성 (torch는 CUDA 버전에 맞춰 따로 설치)
```

환경: Python 3.11, Ultralytics 8.4.220, torch 2.11.0+cu128, RTX 4060 Ti 16GB(학습), RTX 5080(팀 GPU 서버)

## 데이터셋

모든 데이터셋은 AI Hub의 train/validation 구분을 쓰지 않고 **지점(카메라 위치) 단위**로 다시 나눈다. AI Hub 기본 분할은 같은 카메라가 학습·검증에 섞여 성능이 부풀려지기 때문이다.

### 야간 IR

| 항목 | 내용 |
|---|---|
| 원본 | AI Hub 「야간 사건 사고 대응을 위한 IR 열화상 데이터셋」(2022-07 갱신본), 객체데이터이미지만 사용 |
| 필터 | IR만 사용(열화상 제외). 탑승자(오토바이·자전거·킥보드)가 있는 이미지는 통째로 제외 |
| 변환 | 이미지 픽셀은 그대로, 라벨만 정규화 xywh |

| split | 지점 | 이미지 | 사람(박스) |
|---|---|---|---|
| train | 28 | 166,876 | 202,784 |
| val | 3 | 37,454 | 48,564 |
| test | 4 | 36,004 | 41,348 |

필터링: 라벨 1,161,945 → IR 568,132 → 사람만 240,337 → 손상 3장 제외 240,334. test 박스의 59.7%가 G07040 지점, val 박스의 63.1%가 R00006 지점이라 결과는 전체와 카메라 평균을 함께 본다.

```
# 같은 분할 그대로 만들기 (권장)
python scripts/convert_night_ir_person.py --src <Night 폴더> --out <출력 폴더> \
  --group-by site --split-file splits/night/split_cameras.csv --exclude-file splits/night/excluded.txt
python scripts/make_split_manifest.py --data <출력 폴더>
```

2026-12-04 이전 스크립트는 지점 순서를 정렬하지 않아 같은 seed라도 PC마다 분할이 달랐다. 기존 실험과 비교하려면 위처럼 `--split-file`을 쓴다.

### 주간 CCTV

| 항목 | 내용 |
|---|---|
| 원본 | AI Hub 「유동 인구 분석을 위한 CCTV 영상 데이터」(3분 클립, 1920x1080, 3fps 라벨) |
| 선택 | 09~16시 클립, 5초 간격 프레임, 사람이 있는 프레임 + 배경 프레임 10% |
| 분할 | train: ja-ma, ju-ja, sa-bt, sa-st, se-yk / val: ye-ma / test: do-sa |
| 주의 | 오토바이 탑승자도 `person`으로 라벨돼 있고 박스가 오토바이까지 포함한다(야간과 다른 점). 쓰러짐 bbox 비율 규칙의 오탐 후보로 4.3에서 확인 |

| split | 클립 | 사람 있는 이미지 | 배경 이미지 | 박스 |
|---|---|---|---|---|
| train | 2,108 | 41,419 | 4,597 | 96,250 |
| val | 195 | 3,843 | 427 | 8,344 |
| test | 159 | 3,177 | 353 | 7,864 |

```
python scripts/prepare_day_cctv.py plan    --root "<01.데이터 폴더>" --out <출력 폴더>
python scripts/prepare_day_cctv.py extract --root "<01.데이터 폴더>" --out <출력 폴더>   # 전체 약 35분, 약 33GB
```

`--jpg-quality 90`이면 약 20GB. 끝나면 `<출력>/manifest.csv`, `extract_log.txt`, `data_day.yaml`이 생긴다. ju-ja 지점 영상 일부는 1920x1088이라 라벨 좌표를 영상 크기에 맞춰 바꾼다(`extract_log.txt`에 기록).

## 학습

```
# v1 (640), v2 (960) — 야간만, 사전학습 yolo26s.pt에서 시작
yolo detect train data=<야간>/data.yaml model=yolo26s.pt epochs=20 patience=5 imgsz=640 batch=32 name=night_ir_v1
yolo detect train data=<야간>/data.yaml model=yolo26s.pt epochs=20 patience=5 imgsz=960 batch=16 name=night_ir_v2_960

# v3 (960) — 주·야간 통합, v2 best.pt에서 이어 학습 (SGD lr0 0.002, cos_lr, 10 epoch, patience 5)
python scripts/train_daynight.py --night <야간> --day <주간> --v2 <v2 best.pt> train
```

v3는 epoch당 약 1.5시간(RTX 4060 Ti). 설정 전체는 각 실험의 `args.yaml`을 본다. GPU 연산 특성상 같은 설정이어도 가중치가 비트 단위로 같지는 않으므로 아래 성능과 비슷한 범위인지로 재현을 확인한다.

## 평가

```
# v3·v2·사전학습 yolo26s를 야간 test·주간 test로 평가 → runs/detect/daynight_v3_960_eval.csv
python scripts/train_daynight.py --night <야간> --day <주간> --v2 <v2 best.pt> --pretrained <yolo26s.pt> eval

# 크기·카메라별 Recall (Ultralytics val이 저장한 예측을 그대로 사용)
python scripts/analyze_recall_by_size.py --model v3 --data <야간> --out <분석 폴더> \
  --ul-json runs/detect/eval_v3_night/predictions.json --confs f1,0.05,0.1,0.25
```

모델끼리는 같은 conf가 아니라 각 모델의 F1 최대 conf(운영점)에서 비교한다.

v3 채택 기준(12/17 시연 모델 결정):
1. 야간 test Recall·mAP50이 v2보다 2%p 넘게 떨어지지 않음
2. 야간 test 카메라별 Recall이 5%p 이상 떨어진 카메라가 없음
3. 주간 test에서 사전학습 yolo26s 이상

미달이면 시연은 카메라의 `is_ir`에 따라 야간 v2 / 주간 사전학습 yolo26s를 나눠 쓴다.

## 결과 (야간 test, 처음 보는 지점 4곳)

| 모델 | imgsz | P | R | mAP50 | mAP50-95 | 운영 conf (F1 최대) |
|---|---|---|---|---|---|---|
| v1 | 640 | 0.956 | 0.800 | 0.866 | 0.670 | 0.19 |
| **v2** | 960 | 0.951 | 0.821 | 0.885 | 0.717 | **0.11** |
| v2 1280 미세조정 실험 | 1280 | 0.940 | 0.796 | - | - | 0.14 |
| v2를 1280으로 추론 | 1280 | 0.953 | 0.821 | 0.886 | 0.729 | - |
| v3 (주·야간 통합) | 960 | 평가 후 기록 | | | | |

- 현재 기준 모델: **v2, 추론 imgsz 960, conf 약 0.11**
- 남은 약점: 키 40px 미만 사람(Recall 약 0.29). 놓친 작은 사람의 99.6%가 G07040_4 골목 끝 역광 장면
- 1280 미세조정 실험은 로컬 실행 폴더 이름이 `night_ir_v3_1280`이지만, 모델 식별자 v3는 주·야간 통합 모델에 쓴다

## 가중치 위치·버전

| 모델 식별자 | 내용 | 보관 위치 | 학습 조건 |
|---|---|---|---|
| `yolo26s-person-v2` | 야간 IR | 공유 드라이브 (경로 기록 예정) | 야간 train, imgsz 960, 20 epoch |
| `yolo26s-person-v3` | 주·야간 통합 | 평가 후 기록 | v2에서 이어 학습, imgsz 960 |
