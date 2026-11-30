import enum


class Role(str, enum.Enum):
    operator = "operator"
    maintenance = "maintenance"
    director = "director"
    admin = "admin"


class PersonStatus(str, enum.Enum):
    active = "active"
    disabled = "disabled"


class ShiftDefStatus(str, enum.Enum):
    active = "active"
    disabled = "disabled"


class TemplateStatus(str, enum.Enum):
    active = "active"
    archived = "archived"


class DutyStatus(str, enum.Enum):
    scheduled = "scheduled"
    leave_pending = "leave_pending"
    covered = "covered"
    conflict = "conflict"


class DutyMark(str, enum.Enum):
    none = "none"
    swap = "swap"
    cover = "cover"
    substitute = "substitute"


class LeaveStatus(str, enum.Enum):
    pending = "pending"
    awaiting_coverage = "awaiting_coverage"
    approved = "approved"
    rejected = "rejected"
    withdrawn = "withdrawn"
    voided = "voided"


class CoverageStatus(str, enum.Enum):
    pending = "pending"
    effective = "effective"
    rejected = "rejected"
    revoked = "revoked"


class SwapStatus(str, enum.Enum):
    pending = "pending"
    effective = "effective"
    rejected = "rejected"
    director_rejected = "director_rejected"
    cancelled = "cancelled"


class SubstituteStatus(str, enum.Enum):
    pending = "pending"
    effective = "effective"
    rejected = "rejected"
    cancelled = "cancelled"


class LogConclusion(str, enum.Enum):
    normal = "normal"
    abnormal = "abnormal"
