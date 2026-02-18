# Validator Module

Matches LLM-extracted AD/SB data against Textract OCR output to verify accuracy and provide PDF location coordinates (bounding boxes) for each matched field.

**Status**: Currently disabled in page processors. See `TODOS.md` for integration details.

## Module Structure

```
src/validator/
├── service.py                  # ValidationService - main orchestrator
├── field_validator.py          # FieldValidator - enum/date/required validation
├── strategy_selector.py        # StrategySelector - auto-selects best matcher
├── models.py                   # BoundingBox, PDFLocation, MatchResult, etc.
├── exceptions.py               # Custom exceptions
└── matching_strategy/
    ├── matching_strategy.py    # MatchingStrategy base class (ABC)
    ├── spatial_matcher.py      # SpatialMatcher (RECOMMENDED)
    ├── spatial_line_matcher.py # SpatialLineMatcher
    ├── table_matcher.py        # TableMatcher
    └── naive_fuzzy_matcher.py  # NaiveFuzzyMatcher (legacy)
```

## Usage

```python
from src.validator import ValidationService, SpatialMatcher

# With custom matcher (recommended - avoids broken default config)
matcher = SpatialMatcher(threshold=0.8, y_range_above=0.07, y_range_below=0.08)
service = ValidationService(field_matcher=matcher)

# Validate AD entry
result = service.validate_ad_entry(
    ad_data={"ad_number": "FAA 2018-09-04", "description": "...", ...},
    textract_blocks=blocks,
    page_num=1
)

# Check results
print(f"Verified: {result.verified}")
print(f"Confidence: {result.overall_confidence:.2f}")

# Access PDF locations for matched fields
for field_name, match in result.field_matches.items():
    if match:
        print(f"{field_name}: {match.pdf_location.clickable_url}")
```

## Matching Strategies

| Strategy | Use Case | Notes |
|----------|----------|-------|
| `SpatialMatcher` | Camp Systems reports | **Recommended** - asymmetric Y-range filtering |
| `StrategySelector` | Unknown document types | Auto-selects best strategy |
| `TableMatcher` | Well-structured tables | Uses TABLE/CELL blocks |
| `SpatialLineMatcher` | Simple line-based docs | LINE blocks only |
| `NaiveFuzzyMatcher` | Legacy / simple docs | No spatial filtering (contamination risk) |

## What It Does

1. **Field Matching**: Fuzzy matches LLM values to Textract blocks, returns PDF bounding boxes
2. **Field Validation**: Validates enumerations (compliance_status, sb_type, regulatory_authority), date formats, required fields
3. **Confidence Scoring**: Combines LLM confidence with match confidence
4. **Verification**: Pass/fail based on all validations and confidence threshold

## Key Models

- **PDFLocation**: Page number + bounding box + block ID + matched text
- **MatchResult**: LLM value, matched value, confidence, PDF location, verified flag
- **ValidationResult**: All field matches + validations + overall confidence + discrepancies

## Configuration

**Note**: Default configuration via environment variables is currently broken. Use constructor injection:

```python
# Create matcher with explicit settings
matcher = SpatialMatcher(
    threshold=0.8,        # Match confidence threshold
    y_range_above=0.07,   # 7% above anchor (avoid previous entry)
    y_range_below=0.08    # 8% below anchor (capture multi-row entries)
)
service = ValidationService(field_matcher=matcher)
```

See `TODOS.md` → "Validator Module Integration" for config fix options.

## Tests

```bash
pytest tests/test_validator/ -v
```
