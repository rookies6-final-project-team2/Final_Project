# 평가 라벨 v2 (쓰러짐 2클래스 val · test)

fall 정답 중 경계 자세를 person으로 고친 평가용 라벨. 학습 라벨과 원본 `D:/Data/fall_2class`는 바꾸지 않았다 (WBS 4.9). 이미지는 AI Hub · CAUCAFall 데이터라 올리지 않고 파일명만 둔다.

## 판정 기준

| 판정 | 내용 | v2 | v2b |
|---|---|---|---|
| fall | 누움, 엎드림 | fall | fall |
| person | 쪼그림, 무릎 꿇고 상체를 세움, 서 있음 | person | person |
| sit | 바닥에 앉아 상체를 세움 | person | person |
| amb | 네발로 기기, 엎드려 웅크림, 어둡거나 작아 판별 어려움 | fall | person |

CAUCAFall은 천장 카메라라 누운 사람이 세로로 길게 찍힌다. 후보에 들었지만 모두 fall로 두었다.

## 파일

- `review.csv`: 후보 874개(fall 박스 중 세로/가로 0.75 이상)와 판정. `줄`은 라벨 파일의 0부터 센 줄 번호
- `changes_v2.csv`, `changes_v2b.csv`: person으로 바꾼 박스 (v2 272개, v2b 477개)
- `eval_v2.csv`: 원본 · v2 · v2b 라벨로 v6 · v7을 평가한 결과 (imgsz 960, model.val, 지점별 포함)

| 판정 수 | fall | person | sit | amb |
|---|---|---|---|---|
| val | 113 | 86 | 98 | 55 |
| test | 284 | 83 | 5 | 150 |

## 다시 만들기

```
python eval_relabel_candidates.py candidates --root D:/Data/fall_2class --out D:/Data/fall_2class/review_eval_v2
python eval_relabel_candidates.py sheets --root D:/Data/fall_2class --out D:/Data/fall_2class/review_eval_v2
py -3.11 make_eval_v2.py --src D:/Data/fall_2class --draft review.csv
py -3.11 eval_v2.py --models v6=<v6 best.pt> v7=<v7 best.pt> --out <결과 폴더>
```

한계: 후보를 박스 모양으로만 뽑아, 옆으로 넓게 찍힌 쪼그린 자세는 빠졌을 수 있다. R00006에서 v7이 person으로 낸 31개 중 9개가 후보 밖이었다.
