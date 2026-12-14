"""Harbor 0.21 digital task adapters."""

from importlib import import_module

__all__ = ['GuardedDockerEnvironment', 'GuardedNop', 'GuardedOracle']


def __getattr__(name):
    if name in __all__:
        return getattr(import_module('.runner', __name__), name)
    raise AttributeError(name)
