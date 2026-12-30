"""
프레임 표식(marker) 그리기·읽기 (numpy만 사용 → 엔진 컨테이너에서도 동작)

화면 왼쪽 위에 32px 칸 26개를 한 줄로 그린다.
  [흰 기준][검정 기준][frame_no 16비트][cycle 8비트]
H.264로 압축돼도 큰 흑백 칸은 깨지지 않아서 OCR 없이 프레임 번호를 읽을 수 있다.
"""
import numpy as np

CELL = 32          # 칸 한 변(px)
X0, Y0 = 16, 16    # 표식 시작 위치
FRAME_BITS = 16    # frame_no 0~65535 (15fps 기준 약 73분)
CYCLE_BITS = 8     # cycle 0~255


def _cells(frame_no, cycle):
    bits = [1, 0]  # 기준 칸: 흰색, 검정
    bits += [(frame_no >> i) & 1 for i in range(FRAME_BITS - 1, -1, -1)]
    bits += [(cycle >> i) & 1 for i in range(CYCLE_BITS - 1, -1, -1)]
    return bits


def draw(img, frame_no, cycle=0):
    """img(H,W,3 uint8)에 표식을 직접 그린다. 회색 테두리로 배경과 분리."""
    bits = _cells(frame_no, cycle)
    w = CELL * len(bits)
    img[Y0 - 4:Y0 + CELL + 4, X0 - 4:X0 + w + 4] = 128
    for i, b in enumerate(bits):
        x = X0 + i * CELL
        img[Y0:Y0 + CELL, x:x + CELL] = 255 if b else 0
    return img


def read(img):
    """표식을 읽어 (frame_no, cycle)을 돌려준다. 기준 칸 대비가 약하면 None."""
    n = 2 + FRAME_BITS + CYCLE_BITS
    m = CELL // 4  # 칸 가장자리는 압축 번짐이 있어 가운데만 본다
    vals = []
    for i in range(n):
        x = X0 + i * CELL
        patch = img[Y0 + m:Y0 + CELL - m, x + m:x + CELL - m]
        vals.append(float(patch.mean()))
    white, black = vals[0], vals[1]
    if white - black < 80:
        return None
    th = (white + black) / 2
    bits = [1 if v > th else 0 for v in vals[2:]]
    frame_no = int("".join(map(str, bits[:FRAME_BITS])), 2)
    cycle = int("".join(map(str, bits[FRAME_BITS:])), 2)
    return frame_no, cycle


GRID = 4  # 실물 카메라용 화면 지문: 4x4 칸 밝기 평균


def grid(img):
    """표식이 없는 실물 카메라 영상(cam2~cam4)에서 프레임을 맞추는 지문.
    화면을 4x4 칸으로 나눈 밝기 평균 16개. 수신(GStreamer)과 녹화본(ffmpeg)이 같은 H.264 프레임을
    디코딩하므로 값이 거의 같고, 변환 차이로 생기는 고정 오차는 analyze.py 가 프레임 간 변화량으로 지움."""
    small = img[::4, ::4].astype(np.float32).mean(axis=2)
    h, w = small.shape
    h, w = h - h % GRID, w - w % GRID
    cells = small[:h, :w].reshape(GRID, h // GRID, GRID, w // GRID).mean(axis=(1, 3))
    return ";".join(f"{v:.2f}" for v in cells.ravel())


def background(w, h, k):
    """표식 뒤 배경. 움직이는 사각형을 넣어 실제 영상처럼 P-frame에 변화가 생기게 함."""
    img = np.full((h, w, 3), 60, np.uint8)
    img[:, :, 1] = np.linspace(40, 160, w, dtype=np.uint8)[None, :]
    x = (k * 12) % (w - 120)
    img[h // 2 - 60:h // 2 + 60, x:x + 120] = (30, 200, 230)
    return img
