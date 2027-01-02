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
scripts/convert_night_ir_event.py   야간 IR 사건사고 원본 → YOLO 변환·지점 단위 분할 (4.9)
scripts/train_daynight_event.py     사건사고 혼합 학습(v4·v5)과 평가 (4.9)
scripts/blur_heads.py               사람 박스 머리 부분 블러 사본 만들기 (학습 증강·블러 의존 평가)
scripts/inspect_event_labels.py     사건사고 라벨을 트랙·속성별 색으로 그려 확인
scripts/convert_fall_2class.py      사건사고 + CAUCAFall → 쓰러짐 2클래스(person / fall) 데이터셋 (4.9)
scripts/train_fall_2class.py        쓰러짐 2클래스 학습(v6·v7)과 v4 비교 평가 (4.9)
scripts/eval_fall_by_group.py       쓰러짐 2클래스 val·test를 출처·지점·출연자별로 평가 (4.9)
scripts/check_fall_fp.py            야간·주간 사람 데이터에서 fall 예측 박스를 모아 그림으로 확인 (4.9)
scripts/night_lying_stats.py        야간 사람 박스 가로/세로 비율 분포·표본 그림 (4.9)
scripts/night_lying_review.py       야간 누운 모양 박스 검수 그림 만들기 (4.9)
scripts/make_night_2class.py        야간 사람 데이터 → 2클래스(누운 사람 fall) 라벨 사본 (4.9, v7)
scripts/eval_night_2class.py        야간 2클래스 라벨로 평가 (4.9)
scripts/rule_vs_class.py            엔진 쓰러짐 bbox 비율 규칙과 v7 fall 클래스 프레임 단위 비교 (4.9)
scripts/mine_hard_negatives.py      학습에 안 쓴 야간 프레임에서 v7 배경 오탐(하드 네거티브) 찾기 (4.9)
scripts/filter_hard_negatives.py    하드 네거티브 후보 자동 거르기·검수 그림 (4.9)
scripts/compare_hn.py               v7과 하드 네거티브 이어 학습본(v8hn) 비교 평가 (4.9)
scripts/dup_box_check.py            conf 0.10 오탐을 중복 / 그 밖으로 나누고 엔진 중복 필터 전후 비교 (4.9)
scripts/logo_class_check.py         사건사고 영상 가장자리의 밝은 물체를 어떤 클래스로 잡는지 확인 (4.9)
scripts/missed_fall_check.py        한 지점에서 v6만 잡고 v7은 놓친 fall을 원인별로 나눔 (4.9)
scripts/eval_relabel_candidates.py  평가셋 fall 중 경계 자세 후보와 확대 그림 (4.9)
scripts/make_eval_v2.py             평가 라벨 v2 · v2b 사본 만들기 (4.9)
scripts/eval_v2.py                  원본 · v2 · v2b 라벨로 모델 비교 평가 (4.9)
scripts/extract_fp_candidates.py    교육장 카메라 녹화본에서 오탐 후보·사람 프레임을 뽑아 라벨링용 데이터로 저장
tests/test_extract_fp_candidates.py 위 스크립트 시험 (모델 없이 실행)
splits/night/split_cameras.csv       야간 지점 → split 배정 (v1·v2·v3 공통)
splits/night/excluded.txt            야간에서 손상으로 뺀 이미지 3장
splits/night/report.txt              야간 필터링·분할 통계
experiments/night_ir_v2_960/         v2 학습 설정(args.yaml)과 epoch별 기록(results.csv)
experiments/daynight_v3_960/         v3 학습 설정(args.yaml), epoch별 기록(results.csv), test 평가 요약(eval.csv)
splits/night_event/                  사건사고 지점 → split 배정, 선택 이미지 목록과 통계 (4.9)
splits/fall_2class/                  CAUCAFall 출연자 → split 배정 (4.9)
splits/night_2class/                 야간 누운 사람 클립 검수 판정 (make_night_2class.py --review 입력, 4.9)
experiments/daynight_event_v4_960/   v4 설정·기록, v3·v4·v5 평가 결과와 요약(summary.md) (4.9, 후보 미달)
experiments/daynight_event_blur_v5_960/  v5 설정·기록 (4.9, 후보 미달)
experiments/fall_2class_v6_960/      v6 설정·기록, 평가 결과와 요약(summary.md) (4.9, 시연 미적용)
experiments/fall_2class_v7_960/      v7 설정·기록, 평가 결과와 요약(summary.md) (4.9, 시연 미적용)
experiments/fall_2class_v8hn_960/    v7 + 야간 하드 네거티브 이어 학습 기록·비교(summary.md) (4.9, 채택 안 함)
experiments/day_cctv_960/            비교용 주간 전용 모델 설정·기록, 제로샷·사전학습 야간 평가와 요약(summary.md)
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

### 쓰러짐 2클래스 (WBS 4.9)

클래스 `0 person`, `1 fall`. fall은 **몸이 바닥에 닿은 뒤의 자세**로 정의하고, 넘어지는 도중의 프레임은 어느 쪽에도 넣지 않는다. 주간·야간 사람 데이터셋(1클래스)은 그대로 class 0이라 학습 때 함께 묶는다.

| 원본 | 선택 규칙 | 분할 |
|---|---|---|
| AI Hub 야간 IR 사건사고 (IR, R 지점) | '쓰러짐' 이벤트: 전조 → person, 쓰러짐 → fall(구간 처음 8프레임, 약 0.5초 제외). 쓰러짐이 섞인 다른 이벤트(낙차·행인 넘어짐·충돌)는 사람이 여러 명이라 전조만 person. 그 밖의 이벤트는 모두 person. 탑승자 포함 이미지 제외 | `splits/night_event/split_sites.csv` (v4와 같음) |
| [CAUCAFall](https://data.mendeley.com/datasets/7w7fccy7ky) (CC BY 4.0, 출연자 10명 × 동작 10가지, 프레임별 YOLO 박스) | 원래 라벨 사용, 라벨이 바뀌는 프레임 앞뒤 5프레임(0.25초) 제외. 일상동작(걷기·뛰기·줍기·앉기·무릎 꿇기)은 person, 걷기·뛰기는 6프레임 간격 | `splits/fall_2class/caucafall_subjects.csv` (출연자 1~7 train, 8 val, 9~10 test) |

기준을 맞춘 이유: 사건사고의 '쓰러짐' 구간은 무너지기 시작할 때부터, CAUCAFall의 fall은 바닥에 닿은 순간부터라 약 0.5초 차이가 난다. 경계 프레임은 라벨을 바꾸지 않고 뺀다.

| split | 이미지 (사건사고 + CAUCAFall) | person 박스 | fall 박스 |
|---|---|---|---|
| train | 15,386 + 5,536 | 23,879 | 6,541 |
| val | 4,353 + 911 | 5,235 | 2,204 |
| test | 4,413 + 1,954 | 6,041 | 2,321 |

```
python scripts/convert_fall_2class.py --src "<Night 폴더>" --split-file splits/night_event/split_sites.csv \
  --cauca-zip "<Dataset CAUCAFall.zip>" --cauca-split-file splits/fall_2class/caucafall_subjects.csv --out <출력 폴더>   # 약 14GB
```

CAUCAFall 출처 표기: Eraso Guerrero et al., "Dataset for human fall recognition in an uncontrolled environment", Data in Brief 45 (2022), doi:10.17632/7w7fccy7ky. CAUCAFall 9·10번 출연자는 학습에 쓰지 않아 VLM 평가셋(3.8) 클립으로도 쓸 수 있다.

### 야간 2클래스 (WBS 4.9, v7)

야간 객체데이터는 누운 사람도 `person`으로 라벨돼 있어 fall과 부딪친다. 원본은 두고, 누운 사람을 `fall`로 바꾼 사본을 만든다. 정답 박스의 가로/세로(픽셀) 1.6 이상은 fall, 1.3~1.6은 클립 검수 판정, 가장자리에 닿거나 가로 40px 미만은 person 유지. 규칙과 결과는 `experiments/fall_2class_v6_960/summary.md` 5장.

```
python scripts/make_night_2class.py --root C:/night_ir_person --review splits/night_2class --out C:/night_ir_2class
```

`--out` 아래에 2클래스 라벨, 원본 images 폴더로 가는 연결 폴더(junction, 복사 안 함), 제외 이미지를 뺀 `lists/<split>.txt`, `data.yaml`이 생긴다.

## 학습

```
# v1 (640), v2 (960) — 야간만, 사전학습 yolo26s.pt에서 시작
yolo detect train data=<야간>/data.yaml model=yolo26s.pt epochs=20 patience=5 imgsz=640 batch=32 name=night_ir_v1
yolo detect train data=<야간>/data.yaml model=yolo26s.pt epochs=20 patience=5 imgsz=960 batch=16 name=night_ir_v2_960

# v3 (960) — 주·야간 통합, v2 best.pt에서 이어 학습 (SGD lr0 0.002, cos_lr, 10 epoch, patience 5)
python scripts/train_daynight.py --night <야간> --day <주간> --v2 <v2 best.pt> train

# v6 (960) — 쓰러짐 2클래스 + 야간 일부 + 주간, v4 best.pt에서 이어 학습. v7은 --night C:/night_ir_2class 추가
python scripts/train_fall_2class.py yaml
python scripts/train_fall_2class.py train --batch 8
```

v3는 epoch당 약 1.5시간(RTX 4060 Ti). 설정 전체는 각 실험의 `args.yaml`을 본다. GPU 연산 특성상 같은 설정이어도 가중치가 비트 단위로 같지는 않으므로 아래 성능과 비슷한 범위인지로 재현을 확인한다.

## 평가

```
# v3·v2·사전학습 yolo26s를 야간 test·주간 test로 평가 → runs/detect/daynight_v3_960_eval.csv
python scripts/train_daynight.py --night <야간> --day <주간> --v2 <v2 best.pt> --pretrained <yolo26s.pt> eval

# 크기·카메라별 Recall (Ultralytics val이 저장한 예측을 그대로 사용)
python scripts/analyze_recall_by_size.py --model v3 --data <야간> --out <분석 폴더> \
  --ul-json runs/detect/eval_v3_night/predictions.json --confs f1,0.05,0.1,0.25

# 비교용: 주간 CCTV만 학습(v2와 같은 설정) → 사전학습 야간 · 주간 전용 · YOLO-World 제로샷 평가
#   → runs/detect/day_cctv_960_eval.csv (--only pre,day,world 로 일부만)
python scripts/train_daynight.py --night <야간> --day <주간> --pretrained <yolo26s.pt> train_day
python scripts/train_daynight.py --night <야간> --day <주간> --pretrained <yolo26s.pt> eval_extra
```

모델끼리는 같은 conf가 아니라 각 모델의 F1 최대 conf(운영점)에서 비교한다.

v3 채택 기준(원래 12/17 시연 모델 결정 예정, 학습이 일찍 끝나 12/09 판단):
1. 야간 test Recall·mAP50이 v2보다 2%p 넘게 떨어지지 않음
2. 야간 test 카메라별 Recall이 5%p 이상 떨어진 카메라가 없음
3. 주간 test에서 사전학습 yolo26s 이상

미달이면 시연은 카메라의 `is_ir`에 따라 야간 v2 / 주간 사전학습 yolo26s를 나눠 쓴다.

## 오탐 후보 수집 (교육장 카메라 녹화본)

녹화본(`<raw>/cam3/2026-12-28_00-32-58-114457.mp4`, 파일 이름 = 녹화 시작 시각 UTC)을 2초마다 추론해 오탐 후보와 사람 프레임을 뽑는다. imgsz 960과 겹친 박스 제거는 엔진 `DetectionAdapter`와 같다. conf는 `--conf`(기본 0.10)이고 엔진의 `DETECTION_CONF` 환경변수는 읽지 않는다(엔진 임계값을 올려도 낮은 conf 후보를 계속 모으기 위함).

```
python scripts/extract_fp_candidates.py --raw <녹화 폴더> --model <v4 best.pt> --out <출력 폴더> \
  --notes <시간 메모.csv> --cams cam3 cam4 --date 2026-12-28
python scripts/extract_fp_candidates.py ... --limit-minutes 10   # 시험용: 파일마다 앞 10분만
```

- `--notes` CSV 열: `camera,date,start,end,type,memo` (시각은 KST, `type`은 `empty`(사람 없음)·`person`·`object`, 판정에는 `empty`만 씀)
- 박스별 사유(`box_reason`): `fixed`(IoU 0.7 이상인 같은 자리 박스가 2분 넘게 끊기지 않고 30분 이상 계속 나옴. 같은 자리를 마지막으로 본 뒤 2분을 넘겨 다시 나오면 처음부터 다시 센다. **30분 넘게 앉아 있는 사람도 fixed가 될 수 있다**), 나머지는 conf로 `low_conf`(0.10~0.30 미만)·`normal_conf`(0.30 이상). fixed 박스는 conf 판단에서 뺀다. 사람인지 오탐인지는 검수에서 정한다
- 프레임 사유(`reasons`): 위 세 가지 중 해당하는 것 전부 + 빈 시간대 사유 `empty_box`(empty 시간에 박스 있음)·`background`(empty 시간에 박스 없음)
- 5분 중복 제거와 `--max-per-reason`(카메라·날짜·사유별, 시간대별로 고르게)은 사유마다 따로 적용하고 고른 것을 합친다. 여러 사유로 뽑힌 이미지는 한 번만 저장하므로 사유별 장수의 합이 이미지 수보다 클 수 있다. 자세한 기준은 스크립트 맨 위 설명
- 출력: `images/`(원본), `labels/`(YOLO 초안, conf 없음), `preview/`(박스·conf 표시), `boxes.csv`(박스마다 한 줄, `box_reason` 열 포함, `verdict`·`fp_type`은 사람이 채움), `summary.txt`(사유별 장수와 중복 없는 이미지 수). 출력 폴더가 비어 있지 않으면 덮어쓰지 않고 오류로 끝난다
- `--every`는 120초(2분) 이하여야 한다. 더 크면 같은 자리가 항상 끊긴 것으로 계산돼 fixed를 알 수 없어 오류로 끝난다
- 녹화 파일 이름을 UTC 시각으로 읽는다. MediaMTX 컨테이너 시간대를 KST로 바꾸면 파일 이름이 KST로 만들어져 시각이 9시간 어긋난다
- 결과 이미지(`images`, `preview`)에 교육생이 찍혀 있으므로 `--out` 폴더는 팀 드라이브에만 두고 저장소에 올리지 않는다
- 녹화본·이미지는 저장소에 올리지 않는다(`.gitignore`). 시험: `cd model && python -m pytest tests -q`

## 결과

**v3(주·야간 통합)를 기준 모델로 채택했다(12/09).** 채택 기준 세 가지를 모두 통과했다.

### 야간 test (처음 보는 지점 4곳, 이미지 36,004장, 사람 41,348명)

| 모델 | imgsz | P | R | mAP50 | mAP50-95 | 운영 conf (F1 최대) |
|---|---|---|---|---|---|---|
| v1 | 640 | 0.956 | 0.800 | 0.866 | 0.670 | 0.19 |
| v2 | 960 | 0.951 | 0.821 | 0.885 | 0.717 | 0.11 |
| v2 1280 미세조정 실험 | 1280 | 0.940 | 0.796 | - | - | 0.14 |
| v2를 1280으로 추론 | 1280 | 0.953 | 0.821 | 0.886 | 0.729 | - |
| **v3 (주·야간 통합)** | 960 | 0.956 | 0.829 | 0.890 | 0.728 | **0.10** |
| 사전학습 yolo26s (COCO person, 비교용) | 960 | 0.823 | 0.540 | 0.594 | 0.411 | - |
| YOLO-World v2 s 제로샷 (비교용) | 960 | 0.838 | 0.536 | 0.628 | 0.416 | - |
| 주간 전용 (비교용, 12/21) | 960 | 0.804 | 0.380 | 0.406 | 0.230 | - |

### 주간 test (처음 보는 지점, 이미지 3,506장, 사람 7,782명)

| 모델 | imgsz | P | R | mAP50 | mAP50-95 |
|---|---|---|---|---|---|
| 사전학습 yolo26s (COCO person) | 960 | 0.835 | 0.724 | 0.801 | 0.443 |
| v2 (야간 전용) | 960 | 0.319 | 0.175 | 0.135 | 0.067 |
| **v3 (주·야간 통합)** | 960 | 0.922 | 0.805 | 0.884 | 0.595 |
| YOLO-World v2 s 제로샷 (비교용) | 960 | 0.859 | 0.645 | 0.764 | 0.453 |
| 주간 전용 (비교용, 12/21) | 960 | 0.900 | 0.827 | 0.898 | 0.622 |

v2는 주간 영상에서 사람을 거의 찾지 못해(Recall 0.175) 주간에는 쓸 수 없다. 통합 모델이 필요한 근거다. 반대로 주간 전용 모델은 야간 Recall이 0.380이고, 주간 Recall은 v3보다 2.2%p 높다(비교용 표 행, `experiments/day_cctv_960/summary.md`).

### 야간 test 카메라별 Recall (각 모델의 운영 conf: v2 0.11, v3 0.10)

| 카메라 | 사람 수 | v2 | v3 | 차이 |
|---|---|---|---|---|
| A16027_2 | 3,757 | 0.798 | 0.855 | +5.7%p |
| B19017_2 | 937 | 0.990 | 0.991 | +0.1%p |
| G07040_4 | 24,678 | 0.738 | 0.751 | +1.3%p |
| R00003_1 | 4,874 | 0.979 | 0.986 | +0.7%p |
| R00003_2 | 4,579 | 0.996 | 0.997 | +0.1%p |
| R00003_3 | 2,523 | 0.984 | 0.985 | +0.1%p |
| 카메라 평균 | | 0.914 | 0.928 | +1.4%p |

운영 conf에서 전체 Recall 0.821 → 0.835, Precision 0.951 → 0.949, F1 0.881 → 0.889, 오탐은 이미지당 0.05로 같다(1,754 → 1,864개).

### 채택 판단

| 기준 | 결과 |
|---|---|
| 1. 야간 Recall·mAP50이 v2보다 2%p 넘게 떨어지지 않음 | 통과 (Recall +0.8%p, mAP50 +0.5%p) |
| 2. 야간 카메라별 Recall이 5%p 이상 떨어진 카메라 없음 | 통과 (6개 모두 상승) |
| 3. 주간에서 사전학습 yolo26s 이상 | 통과 (Recall +8.1%p, mAP50 +8.3%p) |

- 12/09 기준 모델: v3 (`yolo26s-person-v3`), 추론 imgsz 960, 운영 conf 0.10 (주간·야간 공통). **12/14 시연 모델을 v4로 변경**(아래 사건사고 쓰러짐 보강)
- 남은 약점: 키 40px 미만 사람. 운영 conf에서 Recall 0.216으로 v2(0.289)보다 7.3%p 낮다(사람 3,779명, 전체의 9%). 놓친 사람의 96%가 키 80px 미만이고 대부분 G07040_4 골목 끝 역광 장면이다. 40~80px는 0.736 → 0.778로 올랐다
- 1280 미세조정 실험은 로컬 실행 폴더 이름이 `night_ir_v3_1280`이지만, 모델 식별자 v3는 주·야간 통합 모델에 쓴다
- v3 학습: v2 best.pt에서 이어 학습, 10 epoch(5 epoch 이후 수렴), best는 8 epoch(통합 val mAP50-95 0.798)

### 사건사고 쓰러짐 보강 (WBS 4.9, 12/13)

v3에 AI Hub 사건사고데이터이미지를 더해 이어 학습한 v4·v5는 야간 test Recall이 3~5%p 떨어져 v3 채택 기준(2%p)으로는 **후보 조건 미달**이다. 순수 쓰러짐(1명) 프레임 Recall은 0.20에서 0.96~0.97로 올랐다. 이 과정에서 v3가 얼굴 블러가 있는 사람에 의존한다는 가설이 나왔다(블러 없는 사건사고 이미지 Recall 0.05, 머리 블러 시 0.52). 실물 카메라 확인이 필요하다. 자세한 수치는 `experiments/daynight_event_v4_960/summary.md`.

**12/14 시연 모델을 v4로 변경했다.** 채택 기준은 통과하지 못했지만, 시연 영상 두 개를 엔진으로 직접 돌려(RTX 4060 Ti, conf 0.10) 아래를 확인했다.

| 시연 영상 | v3 | v4 |
|---|---|---|
| cam1 주간 침입·배회(AI Hub trespass03) | 바퀴당 침입 2·배회 1(웅크림 전환 때 짧은 트랙) | 바퀴당 침입 2·배회 1(재진입 때 짧은 트랙), 웅크림 쓰러짐 오탐 없음 |
| 야간 IR 쓰러짐(사건사고 val R00006, 학습 미사용) | 쓰러진 사람 미탐지(12/12 영상 시험 0/5) | 바퀴(15초)마다 fall 1건, start는 조건 만족 2초 뒤 |

- 카메라별로 모델을 나누지 않으려고 하나로 통일했다(엔진은 가중치 하나만 읽음). 운영 conf는 시험 조건과 같은 0.10을 유지한다
- 약점: 야간 test Recall 0.829 → 0.780, 카메라 G07040 −7.0%p · A16027 −5.5%p. 야간 실시간 침입·배회에서 추적이 끊길 수 있다
- 4.9 쓰러짐 클래스 학습과 3.13 미세조정은 v4를 기준으로 이어 간다

### 쓰러짐 2클래스 v6 (WBS 4.9, 12/29)

v4에서 이어 학습해 `person`·`fall` 2클래스로 만들었다. 쓰러짐 2클래스 test에서 fall P 0.947, R 0.908, mAP50 0.951이다. 사람 탐지(클래스 무관, conf 0.10)는 v4보다 나빠지지 않았다(야간 test R 0.797 → 0.809, 주간 test R 0.913 → 0.916). 자세한 수치는 `experiments/fall_2class_v6_960/summary.md`.

| 데이터 | 기준 | v4 | v6 |
|---|---|---|---|
| 야간 test | 사람 P / R (conf 0.10) | 0.898 / 0.797 | 0.928 / 0.809 |
| 주간 test | 사람 P / R (conf 0.10) | 0.545 / 0.913 | 0.486 / 0.916 |
| 쓰러짐 2클래스 test | 사람 P / R (클래스 무관, conf 0.10) | 0.642 / 0.762 | 0.920 / 0.945 |
| 쓰러짐 2클래스 test | fall P / R / mAP50 | - | 0.947 / 0.908 / 0.951 |
| 야간 2클래스 val / test | fall R | - | 0.086 / 0.063 |

- fall이 가장 약한 곳은 사건사고 R00006(val, 시연 야간 쓰러짐 영상의 지점)으로 R 0.722다
- **야간 객체데이터의 누운 사람은 거의 fall로 잡지 못한다.** 그 데이터에서 누운 사람이 `person`으로 라벨돼 있어 그대로 배웠기 때문이다. 누운 사람을 fall로 다시 라벨한 야간 2클래스 데이터로 v7을 학습했다(아래)
- 시연 모델은 v4를 유지한다. 엔진의 쓰러짐 판정은 아직 bbox 가로/세로 비율 규칙이라, fall 클래스를 쓰려면 엔진 쪽 변경도 필요하다

### 쓰러짐 2클래스 v7 (WBS 4.9, 12/31)

v6와 같은 조건에서 야간 데이터만 2클래스 라벨(누운 사람 fall)로 바꿔 v4에서 이어 학습했다. 야간 누운 사람을 fall로 잡게 됐고 쓰러짐 2클래스 test는 v6 수준을 지켰다. 자세한 수치는 `experiments/fall_2class_v7_960/summary.md`.

| 데이터 | 기준 | v6 | v7 |
|---|---|---|---|
| 야간 2클래스 val / test | fall R | 0.086 / 0.063 | 0.842 / 0.969 |
| 쓰러짐 2클래스 test | fall P / R / mAP50 | 0.947 / 0.908 / 0.951 | 0.974 / 0.904 / 0.954 |
| 사건사고 R00006 (val) | fall R / mAP50 | 0.722 / 0.822 | 0.666 / 0.772 |
| 야간 test | 사람 P / R (conf 0.10) | 0.928 / 0.809 | 0.859 / 0.805 |
| 야간 test, R00003 제외 | 사람 P / R (conf 0.10) | 0.920 / 0.741 | 0.919 / 0.736 |
| 주간 test | 사람 P / R (conf 0.10) | 0.486 / 0.916 | 0.450 / 0.916 |

- conf 0.10의 P가 내린 것은 사건사고 영상 화면 가장자리에 잘린 밝은 물체(IR 조명을 받은 나뭇잎 · 반사체)를 사람으로 잡은 오탐 때문이다(R00003 · R00007, 처음에는 로고로 판단했다가 정정). R00003을 빼면 야간 P는 v6와 같다. 이 박스는 모두 person으로 잡히고 fall은 0건이다
- 장면 속 물체라 실제 야간 카메라에서도 날 수 있다. 안 쓴 야간 train 프레임의 배경 오탐으로 이어 학습해 봤으나(v8hn) 주간 재현율이 내려가 채택하지 않았다(아래). 시연 가상 카메라가 R00007 영상을 쓰면 반복 영상을 만들 때 그 자리를 가린다
- 사건사고 R00006 · R00007 fall R이 0.04~0.06 내렸다. R00006에서 v6만 잡은 fall 68개 중 31개는 쪼그려 앉은 자세를 v7이 person으로 낸 것이고, 21개는 fall 박스 위치만 어긋났다(summary.md 6절). 평가셋의 경계 자세 fall 272개를 person으로 고친 평가 라벨 v2로 다시 비교해도 순위는 같았다(val은 v6, test는 v7 우세, R00006 R 0.809 → 0.748, summary.md 7절, `eval_labels_v2/`)
- 시연 모델은 v4를 유지하고, v7은 fall 클래스를 엔진에 붙일 때의 후보로 둔다. 1/9 멘토링에서 bbox 비율 규칙과 비교한다
- **1/2 시연 모델을 v7로 변경했다.** 엔진 쓰러짐 판정도 bbox 비율 규칙에서 fall 클래스 + hold_ms로 바꿨다(WBS 3.35, 비교 결과는 아래 v7 summary.md 9절)

### 쓰러짐 판정: bbox 비율 규칙 vs v7 fall 클래스 (WBS 4.9, 1/1)

엔진 1차 규칙(사람 박스 가로/세로 ≥ 1.2)과 v7 fall 클래스를 쓰러짐 2클래스 v2 라벨 val · test에서 프레임 단위로 비교했다(`scripts/rule_vs_class.py`, hold_ms 지속 조건 제외). 자세한 수치는 `experiments/fall_2class_v7_960/summary.md` 9절.

| 방식 | test P / R | val P / R |
|---|---|---|
| v4 + 규칙 1.2 (현재 엔진) | 0.930 / 0.561 | 0.851 / 0.734 |
| v7 + 규칙 1.2 | 0.955 / 0.755 | 0.885 / 0.883 |
| v7 fall 클래스 | 0.945 / 0.928 | 0.913 / 0.917 |

- 규칙은 정면 · 위에서 본 쓰러짐(CAUCAFall)을 전혀 못 잡는다(R 0.000). 비율을 바꾸면 P와 R이 맞바뀔 뿐이다
- 쓰러짐은 v7 fall 클래스로 판정하고 hold_ms 지속 조건을 붙이는 방식을 1/9 멘토링에서 제안한다

### v7 + 야간 하드 네거티브 이어 학습 v8hn (WBS 4.9, 1/2) — 채택 안 함

v7이 학습에 안 쓴 야간 IR 프레임에서 찾은 배경 오탐 프레임 322장(그림 검수)을 ×5로 더해 3 epoch 이어 학습했다. 주간 test 사람 R이 0.790 → 0.741, mAP50이 0.863 → 0.836으로 내려갔고 fall P는 0.970 → 0.965로 그대로라 채택하지 않았다. 자세한 내용은 `experiments/fall_2class_v8hn_960/summary.md`.

## 가중치 위치·버전

| 모델 식별자 | 내용 | 보관 위치 | 학습 조건 |
|---|---|---|---|
| `yolo26s-person-v2` | 야간 IR (이전 기준) | 공유 드라이브 「최종 프로젝트 (2조) / 모델 가중치」 | 야간 train, imgsz 960, 20 epoch |
| `yolo26s-person-v3` | 주·야간 통합 (12/09 채택, 12/14 v4로 교체) | 공유 드라이브 「최종 프로젝트 (2조) / 모델 가중치」 | v2에서 이어 학습, 야간+주간 train, imgsz 960, 10 epoch(best 8) |
| `yolo26s-person-v4` | 주·야간 + 사건사고(쓰러짐) (12/14 시연 모델, 1/2 v7로 교체) | 공유 드라이브 「최종 프로젝트 (2조) / 모델 가중치」 | v3에서 이어 학습, 야간+주간+사건사고 train, imgsz 960, best 1 epoch(4 epoch 조기 종료). 로컬 `runs/detect/daynight_event_v4_960/weights/best.pt` |
| **`yolo26s-person-fall-v7`** | person · fall 2클래스 (**현재 시연 모델**, 1/2) | 공유 드라이브 「최종 프로젝트 (2조) / 모델 가중치」 | v4에서 이어 학습, 쓰러짐 2클래스 + 야간 2클래스 + 주간 train, imgsz 960, 10 epoch. 로컬 `runs/detect/fall_2class_v7_960_b8/weights/best.pt`. 엔진 쓰러짐 판정은 fall 클래스(`experiments/fall_2class_v7_960/summary.md` 9절) |
