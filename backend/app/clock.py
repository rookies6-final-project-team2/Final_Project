"""서버 시각을 Unix epoch 밀리초로 반환한다."""

import time


def now_ms() -> int:
    return time.time_ns() // 1_000_000
