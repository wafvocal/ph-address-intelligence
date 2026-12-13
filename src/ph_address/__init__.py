"""Evidence-gated parsing and PSGC resolution of messy Philippine addresses."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("ph-address-intelligence")
except PackageNotFoundError:  # running from a source checkout without install
    __version__ = "0.0.0"

__all__ = ["__version__"]
