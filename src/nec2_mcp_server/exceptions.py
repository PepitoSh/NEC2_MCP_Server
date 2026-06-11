"""Exception hierarchy for the NEC2 library API."""


class NEC2Error(Exception):
    """Base exception for all NEC2 library errors."""
    pass


class ValidationError(NEC2Error):
    """Raised when input parameters fail validation.

    Wraps Pydantic ValidationError messages into a single string.
    """
    pass


class ModelError(NEC2Error):
    """Raised when a required precondition is not met.

    Examples: no model exists, no simulation results, no pattern data,
    insufficient frequency points for plotting.
    """
    pass


class SimulationError(NEC2Error):
    """Raised when the NEC2 solver encounters an internal error."""
    pass
