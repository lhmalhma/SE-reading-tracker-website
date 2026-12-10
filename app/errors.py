"""Custom exception hierarchy - lets every layer report problems in a meaningful way
(requirement from the labs: 'handle error situations in a meaningful way')."""


class AppError(Exception):
    """Base class for all expected application errors."""
    status_code = 400

    def __init__(self, message, status_code=None):
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code


class ValidationError(AppError):
    status_code = 422


class NotFoundError(AppError):
    status_code = 404


class AuthError(AppError):
    status_code = 401


class InvalidTransitionError(ValidationError):
    """Raised when a reading-status change is not allowed by the state machine."""


class MetadataProviderError(AppError):
    """An external API failed (timeout, HTTP error, bad JSON, quota...)."""
    status_code = 502
