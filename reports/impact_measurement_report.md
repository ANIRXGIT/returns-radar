# Returns Radar — Intervention Impact Measurement Report

**Phase:** 12 — Intervention Impact Measurement and Business Performance Evaluation  
**Config:** `config/impact_config.json`  
**Engine:** `src/impact_measurement.py`  
**Runner:** `src/run_impact_measurement.py`  
**Outputs:** `data/processed/intervention_impact.csv`, `data/processed/impact_summary.csv`, `data/processed/impact_measurement_details.csv`, `dashboard/data/FactInterventionImpact.csv`, `dashboard/data/FactImpactSummary.csv`

> **Actual Impact Measurement Status: `Awaiting Intervention Data`**  
> Zero interventions have currently been approved, resolved, and assigned a human-confirmed `intervention_effective_date`. Accordingly, zero pre/post impact percentages have been fabricated and `implementation_rate_pct` is reported as **`Unavailable`** (not `0%`).

> **Synthetic Data Disclaimer:** Underlying transaction data is **synthetic and anonymised** — not actual Myntra data. Simple pre/post comparisons are descriptive and do not establish causation.

---

## A. Impact Measurement Overview

| metric | value |
| --- | --- |
| total_actions | 89 |
| pending_approvals | 89 |
| approved_actions | 0 |
| resolved_actions | 0 |
| eligible_interventions | 0 |
| measured_interventions | 0 |
| awaiting_approval | 89 |
| awaiting_intervention | 0 |
| awaiting_cohort_maturity | 0 |
| insufficient_sample | 0 |
| confounded_interventions | 0 |
| observed_improvements | 0 |
| observed_deteriorations | 0 |
| weighted_pre_intervention_rate_pct | Unavailable |
| weighted_post_intervention_rate_pct | Unavailable |
| implementation_rate_pct | Unavailable |

---

## B. Measurement Methodology & C. Intervention Eligibility

- **Required eligibility:** `approval_status = 'Approved'`, `action_status = 'Resolved'`, valid human-entered `intervention_effective_date`, valid structured segment, non-overlapping complete pre/post periods, mature 30-day cohorts, and `>= 30` / `>= 30` delivered items per period.
- **No silent fallbacks:** Unsupported segments return `Unsupported Segment` rather than falling back to the platform rate.

---

## D. Measurement Windows

| Parameter | Value |
| --- | --- |
| `measurement_window_days` | `30` days |
| `wash_in_days` | `0` days |
| `return_observation_window_days` | `30` days (from `dataset_metadata`) |
| `data_as_of_date` | `2026-12-30` (from `dataset_metadata`) |
| Pre-period formula | `[D - W, D - 1]` |
| Post-period formula | `[D + wash_in, D + wash_in + W - 1]` |
| Maturity requirement | `post_period_end + 30 days <= 2026-12-30` |

---

## E–H. Pre/Post Performance & Observed Changes

(none — awaiting eligible completed interventions)

---

## I. Implementation Rate

`Implementation Rate = (Approved & Resolved Actions / Total Approved Actions) × 100`

- **Current value:** **`Unavailable`** *(excludes `Pending Review`, `Rejected`, and `Deferred` actions).*

---

## J. Sample-Size Assessment

- `minimum_pre_intervention_sample = 30`
- `minimum_post_intervention_sample = 30`
- Actions currently flagged `Insufficient Sample`: **`0`**

---

## K. Attribution Limitations & L. Confounded Interventions

- Pre/post return-rate comparisons cannot prove causation due to order-volume shifts, seasonality, product/geographic/customer mix changes, and concurrent interventions.
- Overlapping actions sharing the same `issue_id` or physical segment across overlapping `[pre_start, post_end]` windows are automatically flagged **`Attribution Confounded`** (`0` currently).

---

## M. Measurement Readiness Breakdown

| measurement_status | action_count |
| --- | --- |
| Awaiting Approval | 89 |

---

## N. Validation Results

| # | Check | Result | Details |
| ---: | --- | --- | --- |
| 1 | One impact record per action | PASS | `impact=89, actions=89` |
| 2 | All measurement statuses valid | PASS | `{'Awaiting Approval': 89}` |
| 3 | Zero fabricated impact rates for unapproved actions | PASS | `violations=0` |
| 4 | Unique action_id in impact output | PASS | `unique=89` |

### Automated Tests (`tests/test_impact_measurement.py`)

- **`tests/test_impact_measurement.py`:** `8 passed in 0.65s` (zero warnings — config/metadata/tracker load, eligibility rules, non-overlapping pre/post windows, day-30/31 + Cancelled/RTO + immature boundaries, deteriorated/no-change/zero-pre-rate, incomplete pre/post data, invalid negative wash-in window, insufficient sample, unsupported segment, overlapping/confounded attribution + weighted summary + reproducibility, production zero-fabrication, and SHA-256 immutability).
- **Full regression suite (Phases 03–11):** `128/128` prior tests passed during the full `pytest` run (`136` total collected across all `9` test modules; zero warnings).

---

## O. Business Interpretation

All **`89`** actions are currently unapproved proposals (`Pending Review` / `Proposed`) awaiting human governance decisions, operational execution, and confirmed `intervention_effective_date` entries. Actual impact evaluation will populate automatically when `src/run_impact_measurement.py` is re-run after interventions are completed and post-intervention cohorts mature.
