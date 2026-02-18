"""Task definitions for the AD/SI extraction pipeline.

This module contains task classes invoked by Lambda handlers and
orchestrated by Step Functions.

Example:
    >>> from src.tasks import ProcessDocumentTask
    >>> task = ProcessDocumentTask()
    >>> result = task.execute({"pdf_s3_uri": "s3://...", "pages": "all"})
"""

from __future__ import annotations

from typing import Any

from src.tasks.base import BaseTask
from src.tasks.process_document import ProcessDocumentTask

__all__ = [
    "BaseTask",
    "ProcessDocumentTask",
]


def __getattr__(name: str) -> Any:
    if name == "BaseTask":
        from src.tasks.base import BaseTask

        return BaseTask
    if name == "ProcessDocumentTask":
        from src.tasks.process_document import ProcessDocumentTask

        return ProcessDocumentTask
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
