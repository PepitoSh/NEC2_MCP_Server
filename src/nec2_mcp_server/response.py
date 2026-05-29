"""Response envelope utilities for consistent tool response formatting."""


def success_response(data: dict) -> dict:
    """Wrap successful tool output in a standard envelope.

    Args:
        data: The result data to include in the response.

    Returns:
        A dict with {"success": True, "data": data}.
    """
    return {"success": True, "data": data}


def error_response(message: str) -> dict:
    """Wrap an error message in a standard envelope.

    Args:
        message: A human-readable error description.

    Returns:
        A dict with {"success": False, "error": message}.
    """
    return {"success": False, "error": message}
