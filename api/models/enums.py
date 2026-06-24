from enum import Enum


class UserRole(str, Enum):
    user = "user"
    admin = "admin"


class DifficultyLevel(str, Enum):
    EASY = "EASY"
    MEDIUM = "MEDIUM"
    HARD = "HARD"


class Language(str, Enum):
    python = "python"
    cpp = "cpp"
    java = "java"


class VerdictStatus(str, Enum):
    PENDING = "PENDING"
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    ACCEPTED = "ACCEPTED"
    WRONG_ANSWER = "WRONG_ANSWER"
    TLE = "TLE"
    MLE = "MLE"
    RE = "RE"
    CE = "CE"
    SYSTEM_ERROR = "SYSTEM_ERROR"
