"""Retail QE agent: checks the five capabilities that matter for retail quality in 2027."""

from .agent import QEAgent
from .models import CapabilityResult, Finding, Report, Severity

__all__ = ["QEAgent", "CapabilityResult", "Finding", "Report", "Severity"]
__version__ = "0.1.0"
