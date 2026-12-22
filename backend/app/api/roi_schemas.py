"""R-01 조회·R-02 저장 응답과 R-02 전체 설정 저장 요청."""

from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, field_validator, model_validator


class RoiCommon(BaseModel):
    track_lost_ms: int | None
    cooldown_ms: int | None


class Roi(BaseModel):
    roi_id: str
    name: str
    polygon: list[tuple[float, float]]
    enabled: bool
    rules: list[dict]

    @field_validator("rules")
    @classmethod
    def exclude_min_conf(cls, rules: list[dict]) -> list[dict]:
        """규칙별 파라미터는 유지하고 서버 전용 임계값만 응답에서 제외한다."""
        return [{key: value for key, value in rule.items() if key != "min_conf"} for rule in rules]


class RoiConfigResponse(BaseModel):
    camera_id: str
    config_version: int | None
    updated_at: int | None
    common: RoiCommon | None
    rois: list[Roi]
    applied: None  # 엔진 적용 상태 연동 전


PositiveInt = Annotated[int, Field(strict=True, gt=0)]
Coordinate = Annotated[float, Field(strict=True, ge=0, le=1)]
Weekday = Annotated[int, Field(strict=True, ge=1, le=7)]
TimeOfDay = Annotated[str, Field(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")]


class RoiCommonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    track_lost_ms: PositiveInt
    cooldown_ms: PositiveInt


class ScheduleWindow(BaseModel):
    days: list[Weekday] = Field(min_length=1)
    start: TimeOfDay
    end: TimeOfDay

    @model_validator(mode="after")
    def check_interval(self) -> Self:
        # 자정을 넘기는 구간은 시작 요일을 그대로 사용한다.
        if self.start == self.end:
            raise ValueError("시작과 종료 시각이 같을 수 없습니다.")
        return self


class Schedule(BaseModel):
    tz: Literal["Asia/Seoul"]
    windows: list[ScheduleWindow] = Field(min_length=1)


class RuleParams(BaseModel):
    """미지원 유형도 웹에서 편집 상태로 변환할 때 스케줄을 읽는다."""

    schedule: Schedule | None = None


class IntrusionParams(RuleParams):
    min_ms: PositiveInt
    clear_ms: PositiveInt


class LoiteringParams(RuleParams):
    dwell_ms: int = Field(strict=True, ge=10_000, le=600_000)
    clear_ms: PositiveInt


class LeavingParams(RuleParams):
    requires: Literal["intrusion"]
    lookback_ms: PositiveInt


class FallParams(RuleParams):
    aspect_ratio_min: float = Field(strict=True, gt=0, allow_inf_nan=False)
    hold_ms: PositiveInt
    clear_ms: PositiveInt


_RULE_PARAMS = {
    "intrusion": IntrusionParams,
    "loitering": LoiteringParams,
    "leaving": LeavingParams,
    "fall": FallParams,
}


class RoiRuleRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: str = Field(pattern=r"^\S+$")

    @model_validator(mode="after")
    def check_params(self) -> Self:
        # 검증 결과로 원본을 교체하면 웹이 전달한 확장 필드가 사라진다.
        params = self.model_extra or {}
        if "min_conf" in params:
            raise ValueError("min_conf는 서버 전용 설정입니다.")
        schema = _RULE_PARAMS.get(self.type, RuleParams)
        schema.model_validate(params)
        return self


class RoiRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    roi_id: str = Field(pattern=r"^[a-z0-9-]+$")
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    polygon: list[tuple[Coordinate, Coordinate]] = Field(min_length=3)
    enabled: StrictBool
    rules: list[RoiRuleRequest] = Field(min_length=1)

    @field_validator("polygon")
    @classmethod
    def check_area(cls, polygon: list[tuple[float, float]]) -> list[tuple[float, float]]:
        # 신발끈 공식. 소수 좌표의 이진 반올림 오차로 일직선인 점들이 통과하지 않도록 한다.
        points = [(Decimal(str(x)), Decimal(str(y))) for x, y in polygon]
        twice_area = sum(
            x1 * y2 - x2 * y1
            for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1])
        )
        if twice_area == 0:
            raise ValueError("ROI 영역의 넓이는 0보다 커야 합니다.")
        return polygon


class RoiSaveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    config_version: PositiveInt | None
    common: RoiCommonRequest
    rois: list[RoiRequest]

    @field_validator("rois")
    @classmethod
    def check_rois(cls, rois: list[RoiRequest]) -> list[RoiRequest]:
        if len({roi.roi_id for roi in rois}) != len(rois):
            raise ValueError("ROI ID가 중복됩니다.")
        if len({roi.name for roi in rois}) != len(rois):
            raise ValueError("ROI 이름이 중복됩니다.")
        full = next((roi for roi in rois if roi.roi_id == "roi-full"), None)
        if full is None or not any(rule.type == "fall" for rule in full.rules):
            raise ValueError("roi-full과 해당 영역의 fall 규칙이 필요합니다.")
        return rois
