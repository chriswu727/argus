"""Deprecated compatibility import from argus.domain.detector."""

import warnings

from .domain.detector import Detector as Detector

warnings.warn(
    "argus.detector is deprecated. Import from argus.domain.detector.",
    DeprecationWarning,
    stacklevel=2,
)
