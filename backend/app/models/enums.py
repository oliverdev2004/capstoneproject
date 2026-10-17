from enum import Enum


class UserRole(str, Enum):
    SUPER_ADMIN = "super_admin"
    HOSPITAL_STAFF = "hospital_staff"
    DONOR = "donor"


class BloodType(str, Enum):
    O_NEG = "O-"
    O_POS = "O+"
    A_NEG = "A-"
    A_POS = "A+"
    B_NEG = "B-"
    B_POS = "B+"
    AB_NEG = "AB-"
    AB_POS = "AB+"


class Urgency(str, Enum):
    CRITICAL = "critical"
    URGENT = "urgent"
    ROUTINE = "routine"


class RequestStatus(str, Enum):
    OPEN = "open"
    FULFILLED = "fulfilled"
    CANCELLED = "cancelled"


class MatchStatus(str, Enum):
    SUGGESTED = "suggested"
    CONTACTED = "contacted"
    DONATED = "donated"
    DECLINED = "declined"