"""Shared extraction and measurement error classifications."""
class InvalidPEXError(RuntimeError):
    """The extractor could not preserve the supported physical circuit."""

class InvalidPerfError(RuntimeError):
    """The measurement or reference cannot support a valid grading result."""
