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


class RoiApplied(BaseModel):
    config_source: Literal["file", "mqtt", "none"]
    config_version: int | None


class RoiConfigResponse(BaseModel):
    camera_id: str
    config_version: int | None
    updated_at: int | None
    common: RoiCommon | None
    rois: list[Roi]
    applied: RoiApplied | None


PositiveInt = Annotated[int, Field(strict=True, gt=0)]
Coordinate = Annotated[float, Field(strict=True, ge=0, le=1)]
Weekday = Annotated[int, Field(strict=True, ge=1, le=7)]
TimeOfDay = Annotated[str, Field(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")]


class RoiCommonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    track_lost_ms: PositiveInt
    cooldown_ms: PositiveInt


class ScheduleWindow(BaseModel):
    model_config = ConfigDict(extra="allow")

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
    model_config = ConfigDict(extra="allow")

    tz: Literal["Asia/Seoul"]
    windows: list[ScheduleWindow] = Field(min_length=1)


class RuleBase(BaseModel):
    model_config = ConfigDict(extra="allow")

    schedule: Schedule | None = None

    @model_validator(mode="after")
    def reject_min_conf(self) -> Self:
        if "min_conf" in (self.model_extra or {}):
            raise ValueError("min_conf는 서버 전용 설정입니다.")
        return self


class IntrusionRule(RuleBase):
    type: Literal["intrusion"]
    min_ms: PositiveInt
    clear_ms: PositiveInt


class LoiteringRule(RuleBase):
    type: Literal["loitering"]
    dwell_ms: int = Field(strict=True, ge=10_000, le=600_000)
    clear_ms: PositiveInt


class LeavingRule(RuleBase):
    type: Literal["leaving"]
    requires: Literal["intrusion"]
    lookback_ms: PositiveInt


class FallRule(RuleBase):
    type: Literal["fall"]
    aspect_ratio_min: float = Field(strict=True, gt=0, allow_inf_nan=False)
    hold_ms: PositiveInt
    clear_ms: PositiveInt


RoiRuleRequest = Annotated[
    IntrusionRule | LoiteringRule | LeavingRule | FallRule,
    Field(discriminator="type"),
]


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

    @model_validator(mode="after")
    def check_rule_types(self) -> Self:
        types = [rule.type for rule in self.rules]
        if len(types) != len(set(types)):
            raise ValueError("같은 ROI에 동일한 유형의 규칙을 중복 등록할 수 없습니다.")
        if self.roi_id == "roi-full":
            if types != ["fall"]:
                raise ValueError("roi-full에는 쓰러짐(fall) 규칙 하나만 설정해야 합니다.")
        elif "fall" in types:
            raise ValueError("쓰러짐(fall) 규칙은 roi-full에만 설정할 수 있습니다.")
        return self


class RoiSaveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    config_version: PositiveInt | None
    common: RoiCommonRequest
    rois: list[RoiRequest]

    @field_validator("rois")
    @classmethod
    def check_rois(cls, rois: list[RoiRequest]) -> list[RoiRequest]:
        roi_ids = {roi.roi_id for roi in rois}
        if len(roi_ids) != len(rois):
            raise ValueError("ROI ID가 중복됩니다.")
        if len({roi.name for roi in rois}) != len(rois):
            raise ValueError("ROI 이름이 중복됩니다.")
        if "roi-full" not in roi_ids:
            raise ValueError("roi-full 영역이 필요합니다.")
        return rois
