"""Common exceptions for the bluetail application."""


class BluetailError(Exception):
    """Base exception for all bluetail application errors.

    All custom exceptions in the application should inherit from this class
    to allow for consistent error handling.

    Example:
        >>> raise BluetailError("Something went wrong")
    """

    pass
