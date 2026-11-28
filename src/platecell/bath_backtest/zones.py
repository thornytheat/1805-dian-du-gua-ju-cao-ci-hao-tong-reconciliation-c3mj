from dataclasses import dataclass

from .contracts import plating_Calibration

# 回测覆盖率验收线：槽内实耗落入校准区间的比例须达到 80%。
plating_COVERAGE_TARGET = 0.80
# 槽内留出实耗少于该数量时，覆盖率无法可靠判定，转人工且不占铜。
plating_MIN_AUDIT_SAMPLES = 5
# 局部证据达到该成熟样本数后即停止向全厂锚点收缩。
plating_LOCAL_MATURITY = 16
# 少于该成熟样本数时，局部估计完全不可用，直接沿用全厂锚点。
plating_MIN_LOCAL_LABELS = 3


@dataclass(frozen=True, slots=True)
class plating_ZoneCalibration:
    area: str
    mapping: plating_Calibration
    local_samples: int
    borrow_weight: float
    anchor_status: str
    zone_status: str

    def public(self):
        return {
            'area': self.area,
            'offset': self.mapping.bias,
            'scale': self.mapping.slope,
            'residual_width': self.mapping.radius,
            'calibration_samples': self.local_samples,
            'borrow_weight': round(self.borrow_weight, 6),
            'anchor_status': self.anchor_status,
            'status': self.zone_status,
        }


@dataclass(frozen=True, slots=True)
class plating_ZoneGate:
    area: str
    eligible: bool
    reason: str | None
    audit_samples: int
    covered: int
    coverage: float | None
    calibration: plating_ZoneCalibration

    def public(self):
        return {
            'area': self.area,
            'eligible': self.eligible,
            'reason': self.reason,
            'audit_samples': self.audit_samples,
            'covered': self.covered,
            'coverage': round(self.coverage, 6) if self.coverage is not None else None,
            'coverage_target': plating_COVERAGE_TARGET,
            'calibration': self.calibration.public(),
        }
