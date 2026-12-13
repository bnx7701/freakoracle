# FREAKORACLE
### Evidence-Driven AI Marketing Budget Decision & Allocation Engine

FREAKORACLE is an AI-assisted marketing decision system designed to evaluate campaign evidence, validate operational constraints, identify eligible advertising opportunities, and allocate marketing budgets using evidence-backed decision logic.

It focuses on making marketing budget decisions more transparent, explainable, and auditable.

---

## 1. Problem Statement

Marketing budget allocation often involves fragmented campaign data, incomplete performance reports, conflicting constraints, and uncertain historical outcomes.

Allocating money without validating these conditions can lead to poor decisions and unsupported assumptions.

FREAKORACLE addresses this problem through a structured decision pipeline that evaluates available evidence before recommending budget allocation.

## 2. Core Capabilities

- Campaign and request processing.
- Historical delivery and outcome evidence retrieval.
- Date-aware evidence validation.
- Scope eligibility verification.
- Scope-level and ad-specific monetary cap enforcement.
- Secondary metric validation.
- Candidate generation and filtering.
- Evidence-based cost-per-outcome ranking.
- Budget allocation under monetary constraints.
- Decision provenance and audit reporting.
- Explicit handling of missing and unverified evidence.

## 3. System Architecture

```mermaid
flowchart TD
    A[Marketing Request] --> B[Request Loader]
    B --> C[Evidence Retrieval]
    C --> D[Metrics and Provenance]
    D --> E[Constraint Engine]
    E --> F[Candidate Builder]
    F --> G[Budget Allocator]
    G --> H[Evidence Graph]
    H --> I[Creative and Experiment Analysis]
    I --> J[Independent Audit]
    J --> K[Decision Reasoning]
    K --> L[Final Decision Report]
```

## 4. Decision Pipeline

### Evidence Retrieval
Retrieves relevant campaign data, including scopes, advertisements, deliveries, outcomes, limits, secondary reports, experiments, and video metrics.

### Constraint Validation
Evaluates eligibility, monetary caps, delivery evidence, and secondary metric requirements.

Unknown evidence is not silently treated as a pass.

### Candidate Building
Constructs candidate scope-ad combinations using eligible historical evidence and constraint results.

### Budget Allocation
The current cap-based allocator supports the `cost_per_outcome` objective.

Historical reported cost-per-outcome is used as a ranking heuristic, not as a verified future unit cost.

### Independent Auditing
Checks produced allocations against applicable decision constraints.

Audits are only counted when an allocation is available and an audit is actually performed.

## 5. Safety and Evidence Principles

FREAKORACLE follows several important decision-integrity principles:

- Missing evidence is explicitly identified.
- Zero monetary caps are hard blocks.
- Operational `remaining_capacity` is not interpreted as monetary value.
- Historical performance is not automatically treated as guaranteed future performance.
- Unverified economic values are not presented as confirmed.
- Unsupported objectives do not receive fabricated allocation inputs.
- Audit failures and audits not performed are reported separately.

## 6. Technology Stack

- Python
- SQLite
- Data-driven decision processing
- Decimal-based monetary calculations
- Modular software architecture
- Automated testing with pytest

## 7. Evaluation Results

The system was evaluated against a dataset of 500 marketing decision cases.

| Evaluation Metric | Result |
|---|---:|
| Total cases | 500 |
| Completed cases | 500 |
| Execution errors | 0 |
| Audits passed | 418 |
| Audits failed | 0 |
| Audits not run | 82 |
| Attempted audit pass rate | 100% |
| Fully allocated cases | 278 |
| Partially allocated cases | 98 |
| Allocation unavailable | 124 |
| Total allocated budget | $47,828 |
| Total unallocated budget | $11,088 |

**Audit interpretation:** The 100% pass rate applies to the 418 audits actually attempted. The remaining 82 audits were not run because no valid allocation was produced.

### Regression Testing

- 122 tests passed.
- 13 subtests passed.
- No reported test failures.

## 8. Current Limitations

- The current cap-based allocator supports `cost_per_outcome`.
- `net_value` and `max_confirmed_outcomes` require additional objective-specific verified economic evidence.
- Some cases cannot receive allocations because required monetary limits or performance evidence are missing or invalid.
- Reported historical economics are not independently confirmed future outcomes.

These limitations are intentionally surfaced rather than hidden through assumptions.

## 9. Running the Project

Create and activate a Python virtual environment:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

Install dependencies if a `requirements.txt` is available:

```powershell
pip install -r requirements.txt
```

Run the test suite:

```powershell
python -m pytest -q
```

Run the full evaluation:

```powershell
python code\evaluation\test_full_dataset.py
```

## 10. Evaluation Artifacts

The evaluation produces:

- `evaluation_results/full_dataset_results.csv`
- `evaluation_results/full_dataset_summary.json`

These files contain case-level results and aggregate evaluation statistics.

## 11. Vision

FREAKORACLE aims to develop into a reliable marketing decision intelligence platform that combines evidence validation, constrained optimization, explainable recommendations, and independent verification.

**Mission:** Make marketing budget decisions more transparent, evidence-driven, and accountable.

---

*FREAKORACLE — Evidence before allocation. Verification before trust.*