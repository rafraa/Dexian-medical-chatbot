# Benchmark: Library-Suggested Diagnoses

## T020 SC-001 candidate check (2026-12-09, `qdrant_data_full`)

### Stored findings (`scripts/check_candidates.py`)

| case | top-5 library candidates | result |
|---|---|---|
| lemierre | Acute Pharyngitis, Tonsillitis, Toxocariasis, Streptococcal Pharyngitis, Acute Pyelonephritis | MISS |
| porphyria | Groove Pancreatitis, Rectal Bleeding, Cyclic Vomiting Syndrome, Conjugated Hyperbilirubinemia, Superior Mesenteric Artery Syndrome | MISS |

**SC-001: FAIL (0/2).**

### End-to-end, new pipeline (live intake, one turn each)

| case | live clinical findings | library candidates | ranked differential (explains count) | time |
|---|---|---|---|---|
| lemierre | sore throat resolved; high fever; shaking chills; left cervical lymphadenopathy; cough; dyspnea | Coxsackievirus B Infection, Acute Laryngitis, Febuxostat, IRIS, Dyspnea | Viral pharyngitis with secondary bacterial infection (6), Bacterial pneumonia (4), Acute laryngitis (2, 4 contradicted) | 247 s (includes ~150 s first library load) |
| porphyria | abdominal pain; nausea and vomiting; constipation; tachycardia; **proximal muscle weakness**; dark reddish-brown urine; **hyponatremia (Na 128)**; onset after new pill and diet; two prior episodes around period | Narcotic Bowel Syndrome, Nintedanib, SMA Syndrome, Refeeding Syndrome, Cyclic Vomiting Syndrome | **Refeeding syndrome** (4), Cyclic vomiting syndrome (3), SIADH (2), Rhabdomyolysis (2) | 100 s (about 71 s before) |

### What this shows

- **Restating works (US3).** The intake step turned the lay wording into clinical terms by itself.
- **The library search does not surface rare conditions from findings.**
  - Dense search matches the chapters that discuss the symptoms most: common conditions, symptom chapters and some drug monographs (Febuxostat, Nintedanib). The title filter does not catch drug monographs.
  - Suggestions can actively mislead. Refeeding syndrome, suggested by the library, became the top diagnosis for the porphyria case.
- **The marks are lenient.** The model marked "viral pharyngitis with secondary bacterial infection" as explaining all 6 findings, so ranking by coverage rewards vague, broad diagnoses.

### T021 probes: alternative search methods (offline, same library)

| method | Lemierre rank | porphyria rank |
|---|---|---|
| joined findings, best chunk per chapter, top 40 | not found | not found |
| one search per finding, ranked by number of findings matched | 129 | **3** |
| one search per finding, reciprocal-rank fusion | 129 | 9 |
| chunk votes per chapter (top 300 chunks), raw patient text | not found | 24 |
| disease names *mentioned* in retrieved passages (title gazetteer, 6,973 names) | 49 | 25 |
| differential-style query ("recurrent attacks … triggered by oral contraceptives and fasting") | n/a | 4 |
| differential-style query ("complications of pharyngitis: neck swelling, fever and lung involvement") | not in top 6 (Neck Abscess and Deep Neck Infections are) | n/a |

**Conclusion:** none of the search-only methods tried reliably reaches both rare conditions. Each local search also takes about 3 s on the 230k-chunk library, so methods with many searches eat most of the 30 s budget (SC-005). The benchmarks (T024, T025) were **not run**, since the feature does not meet SC-001.

## Decision (2026-12-09)

The user chose to **turn off the library search and keep it for future rare-disease work**.

- `LIBRARY_CANDIDATES` (library-suggested diagnoses) and `COVERAGE_RANKING` (order computed from the marks) are settings, both **off by default**. With both off, the model ranks the differential itself, as before 004.
- **Still active**: the intake's `clinical_findings` (restating in clinical terms), the numbered findings in the differential prompt, and the explains/contradicts marks. The marks are only used to fill the supporting and conflicting reasons.
- **Not measured on the benchmark**: the still-active parts are small prompt and schema changes. They are covered by the next benchmark run (003 T017).
- **Future work**: a structured rare-disease source (for example Orphanet/HPO phenotype matching) instead of dense search over chapter text; filtering drug monographs out of candidates; stricter marking.

## Benchmark of the still-active parts (003 T017, 2026-12-09)

The restating step and the marks ran in the 003 T017 benchmark, with both flags off. Results and caveats are in `specs/003-full-statpearls-index/benchmark.md` ("T017"). That run changed the library and the code at the same time, so it does not isolate 004's effect. Unsupported claims rose in the common and incomplete categories, which is within the judge's noise but fails the strict gate.
