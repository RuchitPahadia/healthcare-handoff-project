"""Custom exception classes for API responses."""

from fastapi import HTTPException, status
from typing import Optional, Dict, Any


class BaseAPIException(HTTPException):
    """Base exception class for all API errors."""

    def __init__(
        self,
        error_code: str,
        detail: str,
        status_code: int,
        extra: Optional[Dict[str, Any]] = None,
    ):
        self.error_code = error_code
        self.extra = extra or {}
        self.status_code_enum = status_code
        
        detail_body = {
            "error": error_code,
            "message": detail,
        }
        if extra:
            detail_body["details"] = extra

        super().__init__(status_code=status_code, detail=detail_body)


class ValidationError(BaseAPIException):
    """422 Unprocessable: Input validation failed."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(
            error_code="VALIDATION_ERROR",
            detail=message,
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            extra=details,
        )


class TooManyAttempts(BaseAPIException):
    """429: wait before trying again."""

    def __init__(self, retry_after: int):
        super().__init__(
            error_code="TOO_MANY_ATTEMPTS",
            detail="Too many attempts. Wait a few minutes and try again.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )
        self.headers = {"Retry-After": str(retry_after)}


class ResourceNotFound(BaseAPIException):
    """404 Not Found: Resource does not exist."""

    def __init__(self, resource: str, resource_id: Optional[str] = None):
        msg = f"{resource} not found"
        if resource_id:
            msg += f" (ID: {resource_id})"
        super().__init__(
            error_code=f"{resource.upper()}_NOT_FOUND",
            detail=msg,
            status_code=status.HTTP_404_NOT_FOUND,
        )


class Forbidden(BaseAPIException):
    """403 Forbidden: User lacks permission."""

    def __init__(self, message: str = "Insufficient permissions"):
        super().__init__(
            error_code="INSUFFICIENT_PERMISSIONS",
            detail=message,
            status_code=status.HTTP_403_FORBIDDEN,
        )


class Unauthorized(BaseAPIException):
    """401 Unauthorized: Authentication required or failed."""

    def __init__(self, message: str = "Authentication required"):
        super().__init__(
            error_code="UNAUTHORIZED",
            detail=message,
            status_code=status.HTTP_401_UNAUTHORIZED,
        )


class RoleNotSelfAssignable(BaseAPIException):
    """403 Forbidden: signup cannot hand out this role."""

    def __init__(self, role: str):
        super().__init__(
            error_code="ROLE_NOT_SELF_ASSIGNABLE",
            detail=f"The {role} role cannot be chosen at signup. An admin can assign it.",
            status_code=status.HTTP_403_FORBIDDEN,
        )


class EmailAlreadyExists(BaseAPIException):
    """409 Conflict: Email already registered."""

    def __init__(self, email: str):
        super().__init__(
            error_code="EMAIL_ALREADY_EXISTS",
            detail=f"Email {email} already registered",
            status_code=status.HTTP_409_CONFLICT,
        )


class InvalidCredentials(BaseAPIException):
    """401 Unauthorized: Invalid email or password."""

    def __init__(self):
        super().__init__(
            error_code="INVALID_CREDENTIALS",
            detail="Invalid email or password",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )


class InvalidStateTransition(BaseAPIException):
    """409 Conflict: Invalid state transition."""

    def __init__(self, current_status: str, attempted_status: str):
        super().__init__(
            error_code="INVALID_STATE_TRANSITION",
            detail=f"Cannot transition from {current_status} to {attempted_status}",
            status_code=status.HTTP_409_CONFLICT,
        )


class HandoffNotReady(BaseAPIException):
    """409 Conflict: Handoff validation failed."""

    def __init__(self, blocks: list):
        super().__init__(
            error_code="HANDOFF_NOT_READY",
            detail="The handoff is not ready. Fix the listed problems.",
            status_code=status.HTTP_409_CONFLICT,
            extra={"blocks": blocks},
        )


class OpenItems(BaseAPIException):
    """409 Conflict: a handoff cannot be completed while tasks are unfinished."""

    def __init__(self, item_ids: list):
        super().__init__(
            error_code="OPEN_ITEMS",
            detail="Complete every item before completing the handoff",
            status_code=status.HTTP_409_CONFLICT,
            extra={"item_ids": item_ids},
        )


class MRNAlreadyExists(BaseAPIException):
    """409 Conflict: MRN already exists."""

    def __init__(self, mrn: str):
        super().__init__(
            error_code="MRN_ALREADY_EXISTS",
            detail=f"Medical Record Number {mrn} already exists",
            status_code=status.HTTP_409_CONFLICT,
        )


class WardAlreadyExists(BaseAPIException):
    """409 Conflict: a ward has this name already, in any case."""

    def __init__(self, name: str):
        super().__init__(
            error_code="WARD_ALREADY_EXISTS",
            detail=f"A ward named {name} already exists",
            status_code=status.HTTP_409_CONFLICT,
        )


class VersionConflict(BaseAPIException):
    """409 Conflict: the record changed since the caller read it."""

    def __init__(self, current_version: Optional[int], handoff_version: Optional[int] = None):
        details = {"current_version": current_version}
        if handoff_version is not None:
            details["handoff_version"] = handoff_version
        super().__init__(
            error_code="VERSION_CONFLICT",
            detail="The record was changed by someone else. Reload and try again.",
            status_code=status.HTTP_409_CONFLICT,
            extra=details,
        )


class InvalidReceiver(BaseAPIException):
    """422: this user cannot take over a handoff."""

    def __init__(self, message: str):
        super().__init__(
            error_code="INVALID_RECEIVER",
            detail=message,
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )


class InvalidAssignee(BaseAPIException):
    """422: this user cannot be given a task."""

    def __init__(self, message: str):
        super().__init__(
            error_code="INVALID_ASSIGNEE",
            detail=message,
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )


class LastAdmin(BaseAPIException):
    """409 Conflict: the change would leave nobody able to administer accounts."""

    def __init__(self):
        super().__init__(
            error_code="LAST_ADMIN",
            detail="The last active admin cannot be demoted or deactivated",
            status_code=status.HTTP_409_CONFLICT,
        )


class WarningsNotAcknowledged(BaseAPIException):
    """409: submit needs a reason per warning."""

    def __init__(self, warnings: list):
        super().__init__(
            error_code="WARNINGS_NOT_ACKNOWLEDGED",
            detail="Give a reason for each warning.",
            status_code=status.HTTP_409_CONFLICT,
            extra={"warnings": warnings},
        )


class CheckRequired(BaseAPIException):
    """409: no passed check on the current content."""

    def __init__(self):
        super().__init__(
            error_code="CHECK_REQUIRED",
            detail="Pass the receiver check before accepting.",
            status_code=status.HTTP_409_CONFLICT,
            extra=None,
        )


class UndecidedTasks(BaseAPIException):
    """409: proposed tasks without a decision."""

    def __init__(self, item_ids: list):
        super().__init__(
            error_code="UNDECIDED_TASKS",
            detail="Accept, decline or query every proposed task first.",
            status_code=status.HTTP_409_CONFLICT,
            extra={"item_ids": item_ids},
        )


class CheckAttemptsUsed(BaseAPIException):
    """409: too many failed checks."""

    def __init__(self, failed_attempts: Optional[int] = None):
        super().__init__(
            error_code="CHECK_ATTEMPTS_USED",
            detail="No more check attempts on this content. Return the handoff or override.",
            status_code=status.HTTP_409_CONFLICT,
            extra=None if failed_attempts is None else {"failed_attempts": failed_attempts},
        )


class CheckInProgress(BaseAPIException):
    """423: the receiver cannot read during a check."""

    def __init__(self, check_id: str):
        super().__init__(
            error_code="CHECK_IN_PROGRESS",
            detail="The handoff is hidden while your check is open.",
            status_code=status.HTTP_423_LOCKED,
            extra={"check_id": check_id},
        )


class OwnsOpenWork(BaseAPIException):
    """409: deactivation would orphan work."""

    def __init__(self, item_ids: list, responsible: list):
        super().__init__(
            error_code="OWNS_OPEN_WORK",
            detail="Reassign this user's open tasks and handoffs first.",
            status_code=status.HTTP_409_CONFLICT,
            extra={"item_ids": item_ids, "responsible": responsible},
        )


class AlreadyInSession(BaseAPIException):
    """409: the sender is handing these patients over in an open shift handover."""

    def __init__(self, patient_ids: list):
        super().__init__(
            error_code="ALREADY_IN_SESSION",
            detail="You are already handing over some of these patients.",
            status_code=status.HTTP_409_CONFLICT,
            extra={"patient_ids": patient_ids},
        )


class HandoffInSession(BaseAPIException):
    """409: a shift handover is between two people."""

    def __init__(self):
        super().__init__(
            error_code="HANDOFF_IN_SESSION",
            detail="Take the patient out of the shift handover before you change the receiver.",
            status_code=status.HTTP_409_CONFLICT,
        )


class SessionNotFinished(BaseAPIException):
    """409: a shift handover ends when every patient is accepted, overridden or returned."""

    def __init__(self, handoff_ids: list):
        super().__init__(
            error_code="SESSION_NOT_FINISHED",
            detail="Some patients are not handed over or returned yet.",
            status_code=status.HTTP_409_CONFLICT,
            extra={"handoff_ids": handoff_ids},
        )


class SessionFull(BaseAPIException):
    """409: a shift handover takes a limited number of patients, however they are added."""

    def __init__(self, limit: int, total: int):
        super().__init__(
            error_code="SESSION_FULL",
            detail=f"A shift handover takes at most {limit} patients. This one has {total}.",
            status_code=status.HTTP_409_CONFLICT,
            extra={"limit": limit, "total": total},
        )


class SessionEnded(BaseAPIException):
    """409: an ended shift handover does not change any more."""

    def __init__(self):
        super().__init__(
            error_code="SESSION_ENDED",
            detail="This shift handover has ended.",
            status_code=status.HTTP_409_CONFLICT,
        )


class AlreadyAnswered(BaseAPIException):
    """409: a question to the sender is answered once."""

    def __init__(self):
        super().__init__(
            error_code="ALREADY_ANSWERED",
            detail="This question already has an answer.",
            status_code=status.HTTP_409_CONFLICT,
        )


class UnknownFact(BaseAPIException):
    """422: a question about a fact the handoff does not have."""

    def __init__(self):
        super().__init__(
            error_code="UNKNOWN_FACT",
            detail="That fact is not part of this handoff.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )


class NotCurrentQuestion(BaseAPIException):
    """409: a stale or repeated answer."""

    def __init__(self):
        super().__init__(
            error_code="NOT_CURRENT_QUESTION",
            detail="That is not the current question of this check.",
            status_code=status.HTTP_409_CONFLICT,
            extra=None,
        )


class UnknownOption(BaseAPIException):
    """422: an option, unit, time or account that cannot be read or chosen."""

    def __init__(self):
        super().__init__(
            error_code="UNKNOWN_OPTION",
            detail="That choice cannot be read or is not available for this question.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            extra=None,
        )


class WrongAnswerForm(BaseAPIException):
    """422: not exactly one form of answer, or the form of another kind of question."""

    def __init__(self):
        super().__init__(
            error_code="WRONG_ANSWER_FORM",
            detail="Send the one form of answer this question asks for.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            extra=None,
        )


class UnreadableAmount(BaseAPIException):
    """422: a dose amount that is not one positive number."""

    def __init__(self):
        super().__init__(
            error_code="UNREADABLE_AMOUNT",
            detail="Enter the amount as one positive number, such as 0.5.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            extra=None,
        )
