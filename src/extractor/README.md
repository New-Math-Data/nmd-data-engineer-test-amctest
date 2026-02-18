# Extractor Module

Orchestrates AD/SB extraction from PDF documents using Bedrock LLM and Textract.

## Overview

This module provides a unified `PageProcessor` with two extraction modes:
- **Standard mode** (`use_textract=False`): LLM-only extraction from PDF images
- **Hybrid mode** (`use_textract=True`): Textract parsing + LLM cross-validation

## Pipeline Integration

```
Step Functions Pipeline:
  Preprocess (Lambda) → Textract (ECS) → Process (ECS)
                                              ↑
                                        This module
```

The `ProcessDocumentTask` ECS task uses `PageProcessor` to:
1. Extract structured AD/SB data from PDF pages
2. Optionally use Textract data for hybrid extraction
3. Return enriched results with extraction metadata

## Key Components

| Component | Purpose |
|-----------|---------|
| `PageProcessor` | Unified processor with `use_textract` flag |
| `processing_helpers` | Shared utilities (Textract blocks, conversions) |
| `AD` / `SB` | Output models with extraction metadata |
| `PageResult` | Per-page results container |

## Usage

```python
from src.extractor import PageProcessor

# Standard LLM-only approach
processor = PageProcessor(skip_validation=True)
results = processor.process_pages({1: pdf_bytes}, batch_size=1)

# Hybrid approach (Textract + LLM)
hybrid = PageProcessor(skip_validation=True, use_textract=True)
results = hybrid.process_pages({1: pdf_bytes}, batch_size=1)

# Batch processing (multiple pages per LLM call)
results = processor.process_pages(
    pages_data={1: pdf_bytes_1, 2: pdf_bytes_2},
    batch_size=2
)
```

## Configuration

Processors accept `ExtractionConfig` for model settings:
```python
from src.bedrock.models import ExtractionConfig

config = ExtractionConfig(
    model_id="anthropic.claude-sonnet-4-20250514-v1:0",
    enable_few_shot=True,
    enable_prompt_caching=True,
)
processor = PageProcessor(config=config, use_textract=True)
```

## Prompt Dispatch Logic

The processor builds prompts (via `src.extractor.prompts` registry) and calls different Bedrock methods based on batch size:

| batch_size | use_textract | Method Called             | Notes                         |
|------------|--------------|--------------------------|-------------------------------|
| 1          | False        | `extract_page()`         | Standard prompt               |
| 1          | True         | `extract_page()`         | Hybrid context baked in prompt|
| >1         | False        | `extract_pages()`        | Multi-page prompt             |
| >1         | True         | `extract_pages_hybrid()` | Multi-page hybrid prompt      |

## Notes

- `skip_validation=True` bypasses Textract validation (validation service is currently disabled)
- Use `set_textract_cache()` for batch mode to avoid per-page Textract calls
- The `process_page()` convenience method has been removed; use `process_pages({page_num: pdf_bytes}, batch_size=1)` instead
