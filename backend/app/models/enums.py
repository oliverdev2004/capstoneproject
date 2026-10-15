from enum import Enum


class UserRole(str, Enum):
    SUPER_ADMIN = "super_admin"
    HOSPITAL_STAFF = "hospital_staff"
    DONOR = "donor"


class BloodType(str, Enum):
    A_POS = "A+"
    A_NEG = "A-"
    B_POS = "B+"
    B_NEG = "B-"
    AB_POS = "AB+"
    AB_NEG = "AB-"
    O_POS = "O+"
    O_NEG = "O-"


class Urgency(str, Enum):
    ROUTINE = "routine"
    URGENT = "urgent"
    CRITICAL = "critical"


class RequestStatus(str, Enum):
    SUGGESTED = "suggested"
    CONTACTED = "contacted"
    DONATED = "donated"
    DECLINED = "declined"