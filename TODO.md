# BlueTail Extraction Pipeline - Development Roadmap

This document outlines possible features and improvements to the original POC implementation.

Some of these are highly recommended to be implemented before moving to production.

They are organized by priority with Impact and Complexity ratings, but can be implemented at the team's discretion

**Rating Scale:**

- **Impact**: High (H) / Medium (M) / Low (L) - How important is this feature?
- **Complexity**: High (H) / Medium (M) / Low (L) - How difficult to implement?

---

## Summary Table

| #   | Feature                                  | Impact | Complexity | Category        |
| --- | ---------------------------------------- | ------ | ---------- | --------------- |
| 1   | Shared AD/SB Field Definitions           | H      | L          | Maintainability |
| 2   | Incremental Checkpointing                | H      | M          | Reliability     |
| 3   | Step Functions Map Parallelization       | H      | H          | Performance     |
| 4   | Usage Metrics Output                     | M      | L          | Observability   |
| 5   | Extraction Results Format (Page-Grouped) | M      | M          | Output          |
| 6   | Post-Processing Validation & Alerting    | M      | M          | Quality         |
| 7   | Parsed Textract Output to S3             | M      | L          | Debugging       |
| 8   | Result Versioning & History              | M      | M          | Traceability    |
| 9   | Configuration Snapshot                   | M      | L          | Reproducibility |
| 10  | Document Type Detection                  | M      | H          | Automation      |
| 11  | Bedrock API Retry Logic                  | M      | L          | Reliability     |
| 12  | Validator Module Integration             | L      | M          | Enhancement     |
| 13  | Textract Smart Cache                     | L      | L          | Performance     |
| 14  | SB Type / Compliance Status Derivation   | L      | L          | Data Quality    |
| 15  | Structured Logging                       | L      | L          | Observability   |

---

## High Priority

### 1. Shared AD/SB Field Definitions

**Impact: High | Complexity: Low**

**Problem:** AD/SB field definitions are duplicated in `bedrock/models.py` (ADField/SBField) and `extractor/models.py` (AD/SB). Types can drift out of sync - e.g., `compliance_cycles` is `int` in bedrock but `float` in extractor, causing Pydantic validation errors when LLM returns decimal values.

**Solution:**

- Create shared base models with common field definitions in `src/common/ad_sb_fields.py`
- Both `ADField`/`SBField` (bedrock) and `AD`/`SB` (extractor) inherit from these bases
- Layer-specific fields added in subclasses (e.g., `llm_confidence` for bedrock, `pdf_locations` for extractor)

**Example Structure:**

```python
# src/common/ad_sb_fields.py
class ADFieldsBase(BaseModel):
    ad_number: str
    compliance_cycles: Optional[float] = None  # Single source of truth
    # ... all shared fields

# src/bedrock/models.py
class ADField(ADFieldsBase):
    llm_confidence: float = Field(default=1.0)

# src/extractor/models.py
class AD(ADFieldsBase):
    regulatory_authority: str  # Override to make required
    pdf_locations: Dict[str, PDFLocation] = Field(default_factory=dict)
    extraction_metadata: ExtractionMetadata
```

**Key Files:**

- `src/common/ad_sb_fields.py` (new)
- `src/bedrock/models.py`
- `src/extractor/models.py`

---

### 2. Incremental Checkpointing

**Impact: High | Complexity: Medium**

**Problem:** Job failure = complete loss of progress. A 1000-page report failing at page 900 means re-processing everything.

**Solution:**

- Write checkpoint files as batches complete: `checkpoints/batch_001.json`, `batch_002.json`
- Track progress in `checkpoints/manifest.json`
- On restart, skip completed batches

**Key Files:**

- `src/checkpointing/` (new module)
- `src/tasks/process_document.py`

---

### 3. Step Functions Map Parallelization

**Impact: High | Complexity: High**

**Problem:** Large reports processed sequentially in single ECS task. 1000 pages = long runtime + timeout risk.

**Solution:**

- Split report into batches (e.g., 100 pages each)
- Use Step Functions Map state for parallel processing
- New architecture: `RunTextract → SplitPages → Map[ProcessDocument x N] → AggregateResults`

**Key Files:**

- `src/tasks/split_pages.py` (new)
- `src/tasks/aggregate_results.py`
- `terraform/modules/step_functions/main.tf`

**Key Decisions:**

- Handle entries spanning page boundaries
- Set MaxConcurrency to avoid throttling

---

## Medium Priority

### 4. Usage Metrics Output

**Impact: Medium | Complexity: Low**

**Problem:** No persistent record of costs (tokens, Textract pages, runtime) for analysis.

**Solution:** Save `usage.json` with each extraction:

```json
{
  "bedrock": {
    "input_tokens": 150000,
    "output_tokens": 25000,
    "estimated_cost_usd": 2.5
  },
  "textract": { "pages_processed": 100, "estimated_cost_usd": 1.5 },
  "summary": { "total_cost_usd": 4.0, "cost_per_page": 0.04 }
}
```

**Key Files:**

- `src/tasks/process_document.py`
- `src/common/pricing.py` (new)

---

### 5. Extraction Results Format (Page-Grouped)

**Impact: Medium | Complexity: Medium**

**Problem:** Current output is flat arrays (`ads: [], sbs: []`). No page info, timing, or metadata.

**Solution:** Page-grouped structure with metadata:

```json
{
  "metadata": { "total_pages": 10, "total_ads": 45, "model_id": "..." },
  "pages": [
    { "page_num": 1, "ads": [...], "sbs": [...], "processing_time_ms": 8310 }
  ],
  "summary": { "ads": [...], "sbs": [...] }
}
```

**Key Files:**

- `src/tasks/process_document.py`
- `src/tasks/models.py`

---

### 6. Post-Processing Validation & Alerting

**Impact: Medium | Complexity: Medium**

**Problem:** No deterministic validation of extracted fields. No alerting on failures.

**Solution:**

- **Validation rules:** Required fields, format checks, enum validation, cross-field rules
- **Alerting:** SNS notifications for job failures, high error rates
- Output: `validation_report.json` with issues by severity

**Validation Examples:**
| Rule | Severity |
|------|----------|
| `ad_number` required | Error |
| Date format `DD-MMM-YYYY` | Warning |
| `compliance_status` in enum | Warning |

**Key Files:**

- `src/validation/` (new module)
- `src/alerting/` (new module)
- `terraform/modules/alerting/`

---

### 7. Parsed Textract Output to S3

**Impact: Medium | Complexity: Low**

**Problem:** In hybrid mode, parsed Textract data is generated but not saved for debugging.

**Solution:** Save to `{output_prefix}/parsed_textract/`:

- `parsed.json` - Structured entries
- `formatted.md` - Human-readable markdown

**Key Files:**

- `src/tasks/process_document.py`
- `src/textract/parser.py` (already has the functions)

---

### 8. Result Versioning & History

**Impact: Medium | Complexity: Medium**

**Problem:** Re-extraction overwrites previous results. Can't compare across runs.

**Solution:**

- Store versions: `versions/v001_20251208_120000/extracted_results.json`
- Track in `version_manifest.json` with model, profile, counts
- Support comparison between versions

**Key Files:**

- `src/versioning/` (new module)
- `src/tasks/process_document.py`

---

### 9. Configuration Snapshot

**Impact: Medium | Complexity: Low**

**Problem:** Can't reproduce exact extraction without knowing settings used.

**Solution:** Save `config.json` with each run:

```json
{
  "extraction": { "model_id": "...", "approach": "hybrid", "batch_size": 5 },
  "prompts": { "system_prompt_hash": "sha256:...", "few_shot_count": 3 },
  "environment": { "git_commit": "abc1234" }
}
```

**Key Files:**

- `src/config/snapshot.py` (new)
- `src/tasks/process_document.py`

---

### 10. Document Type Detection

**Impact: Medium | Complexity: High**

**Problem:** Extraction profile must be manually specified. Different MRO systems have different layouts.

**Solution:**

- Analyze first 1-2 pages to detect format (CAMP, CESCOM, etc.)
- Auto-select extraction profile
- Detection signals: header text, column structure, date formats

**Key Files:**

- `src/detection/` (new module)
- `config/extraction_profiles.yaml`

---

### 11. Bedrock API Retry Logic

**Impact: Medium | Complexity: Low**

**Problem:** API calls fail on transient errors with no retry.

**Solution:**

- Exponential backoff: 2s, 4s, 8s (max 3 retries)
- Retry on: `ReadTimeoutError`, `ThrottlingException`, `ServiceUnavailableException`
- Don't retry: `ValidationException`, `AccessDeniedException`

**Key Files:**

- `src/bedrock/service.py`

---

## Low Priority

### 12. Validator Module Integration

**Impact: Low | Complexity: Medium**

**Problem:** ValidationService exists but is disabled. Has broken config references.

**Solution:**

- Fix `_create_default_matcher()` in `src/validator/service.py`
- Uncomment imports in page processors
- Add validation settings to extraction profiles

**Key Files:**

- `src/validator/service.py`
- `src/extractor/page_processor.py`
- `src/extractor/hybrid_page_processor.py`

---

### 13. Textract Smart Cache

**Impact: Low | Complexity: Low**

**Problem:** Textract runs every time, even if cached results exist.

**Solution:**

- Check for existing `textract_job/raw.json` before running
- Add `skip_if_cached` flag
- Optional: cache invalidation based on PDF hash

**Key Files:**

- `src/tasks/run_textract.py`

---

### 14. SB Type / Compliance Status Derivation

**Impact: Low | Complexity: Low**

**Problem:** `sb_type` and `compliance_status` should be derived from source fields.

**Solution:**

- Derive `sb_type` from "Disposition" field
- Set `compliance_status = "Complied With"` when MOS contains "EFF"
- Set `compliance_status = "Open"` when dates/MOC are empty

**Key Files:**

- `src/bedrock/prompts/` - Update extraction prompts

---

### 15. Logging

**Impact: Low | Complexity: Low**

Investigate the current logging to see what needs to be improved.

This will be especially important when we start to parallelize the processing.

**Key Files:**

- `src/common/logging.py`

---

## Appendix: Feature Dependencies

```
                    ┌──────────────────┐
                    │  Checkpointing   │
                    └────────┬─────────┘
                             │
                             ▼
┌─────────────────┐    ┌──────────────────┐
│ Document Type   │───▶│  Map Parallel    │
│   Detection     │    │   Processing     │
└─────────────────┘    └────────┬─────────┘
                                │
                                ▼
┌─────────────────┐    ┌──────────────────┐    ┌─────────────────┐
│ Config Snapshot │───▶│ Result Versioning│◀───│  Usage Metrics  │
└─────────────────┘    └────────┬─────────┘    └─────────────────┘
                                │
                                ▼
                       ┌──────────────────┐
                       │ Validation &     │
                       │   Alerting       │
                       └──────────────────┘
```


Assess and design a feedback mechanism to capture user corrections to generate outputs and determine how this feedback can be leveraged to improve prompts, extraction logic, and system behavior over time.


# Recent TODOS:

Figure out some reasonable integration testing. Some process to smoothly check that everything is working
Need to reexamine our retry functionality in the step function workflow. How can we test this?
Need to update validation harness so that it works with changes
Need to update the bedrock module because we are now going to have multiple reports with different prompts - might be a good idea to think about this system
Need to think about promppt versioning and orchestration and the best way to handle this
