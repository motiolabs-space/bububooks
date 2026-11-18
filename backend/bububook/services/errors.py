"""Domain errors raised by services. The API layer turns them into HTTP responses.

Messages may be shown to the user, so they are written in Bahasa Indonesia.
"""


class DomainError(Exception):
    status_code = 400

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFoundError(DomainError):
    status_code = 404


class ConflictError(DomainError):
    status_code = 409


class InvalidInputError(DomainError):
    status_code = 422
