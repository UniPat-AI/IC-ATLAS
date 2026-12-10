"""Compatibility name for validated implementation-directory compiler options."""
from bundle_compile import compilation_options


def include_options(sources):
    return compilation_options(sources)
