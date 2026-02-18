"""Report family classifier.

Determines whether a PDF report is ADSI (AD/SB tracking) or Status
(Inspections/Components/Maintenance) by analyzing the first N pages
with Claude Haiku via Bedrock.
"""

from src.classifier.examples import ClassifierExample
from src.classifier.examples import load_examples
from src.classifier.models import ClassificationResult
from src.classifier.models import ClassifierConfig
from src.classifier.service import ClassifierService

__all__ = [
    "ClassificationResult",
    "ClassifierConfig",
    "ClassifierExample",
    "ClassifierService",
    "load_examples",
]
