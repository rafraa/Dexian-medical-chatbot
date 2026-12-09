from src.clinical.grounding import (
	strip_deferred_care,
	strip_unsupported_quantities,
	strip_unsupported_treatments,
)
from src.clinical.intake import NOT_COVERED_TEXT


def _passages(text: str) -> list[dict]:
	return [{"text": text, "source": "a.nxml", "page": 1, "jurisdiction": "US", "score": 1.0}]


ANSWER = """### Likely diagnosis
1. BRASH syndrome — potassium 6.4 mmol/L, dose of metoprolol 50 mg daily reported.

### First-line treatment
- Intravenous calcium gluconate 10 mL of 10% solution.
- Atropine 0.5–1 mg IV every 3–5 minutes.
- Treat the underlying cause.

### Dosing
- Calcium gluconate 1–2 g in 500 mL D5W over 2–3 hours.
"""


def test_unsupported_plan_quantities_are_removed() -> None:
	cleaned, removed = strip_unsupported_quantities(
		ANSWER, _passages("Give calcium gluconate 10 mL of a 10% solution intravenously.")
	)

	assert removed == 2
	assert "Atropine 0.5–1 mg" not in cleaned
	assert "calcium gluconate 10 mL" in cleaned
	assert "Treat the underlying cause." in cleaned
	assert "1–2 g in 500 mL" not in cleaned
	# The emptied Dosing section is flagged as a gap.
	assert cleaned.rstrip().endswith(NOT_COVERED_TEXT)


def test_diagnosis_section_values_are_left_alone() -> None:
	cleaned, _ = strip_unsupported_quantities(ANSWER, _passages("nothing relevant"))
	assert "metoprolol 50 mg daily" in cleaned


def test_supported_ranges_and_units_are_kept() -> None:
	answer = "### Dosing\n- Atropine 0.5 to 1 mg IV; vitamin B12 1000 µg monthly."
	cleaned, removed = strip_unsupported_quantities(
		answer, _passages("atropine 0.5-1 mg; cyanocobalamin 1000 mcg")
	)
	assert removed == 0
	assert cleaned == answer


def test_answer_without_plan_is_unchanged() -> None:
	answer = "It is probably a cold. Paracetamol 500 mg can help."
	assert strip_unsupported_quantities(answer, _passages("")) == (answer, 0)


PLAN = """### Likely diagnosis
1. Stable angina

### First-line treatment
- **Beta-blockers** to reduce angina episodes.
- **Ranolazine** if symptoms persist.
- Sublingual nitroglycerin for acute attacks.

---

### Alternatives & contraindications
- **Ivabradine** when beta-blockers are not tolerated.

### Monitoring & follow-up
- Ranolazine levels are never checked here.
"""


def test_treatment_bullets_need_their_terms_in_the_excerpts() -> None:
	cleaned, removed = strip_unsupported_treatments(
		PLAN,
		_passages("Beta-blockers are first line. Sublingual nitroglycerin relieves acute attacks."),
	)

	assert removed == 2
	assert "**Beta-blockers**" in cleaned
	assert "Sublingual nitroglycerin" in cleaned
	assert "Ranolazine** if" not in cleaned
	assert "Ivabradine" not in cleaned
	# The emptied alternatives section is flagged; monitoring is not checked.
	assert f"### Alternatives & contraindications\n{NOT_COVERED_TEXT}" in cleaned
	assert "Ranolazine levels are never checked here." in cleaned


def test_a_rule_line_does_not_count_as_section_content() -> None:
	answer = "### Dosing\n- **Atropine** 0.5 mg.\n---\n### When to refer\n- Cardiology."
	cleaned, removed = strip_unsupported_treatments(answer, _passages("nothing relevant"))
	assert removed == 1
	assert cleaned.startswith(f"### Dosing\n{NOT_COVERED_TEXT}")


URGENT_ANSWER = """### Likely diagnosis
Pneumonia; review within 2 days is not a plan line here.

### Immediate actions & red flags
- Seek emergency care immediately.

### Monitoring & follow-up
- Monitor oxygen levels closely.
- Follow up within 24–48 hours to assess response.
- Recheck in 1 week.

### When to refer
- See your GP in a few days if not better.
"""


def test_urgent_answer_loses_bullets_that_defer_care() -> None:
	cleaned, removed = strip_deferred_care(URGENT_ANSWER)

	assert removed == 3
	assert "Monitor oxygen levels closely." in cleaned
	assert "24–48 hours" not in cleaned
	assert "1 week" not in cleaned
	# The emptied referral section points back to the urgent advice.
	assert "### When to refer\n- Follow the urgent advice above" in cleaned
	# The diagnosis section is not a plan section and is left alone.
	assert "review within 2 days" in cleaned


def test_short_waits_are_kept() -> None:
	answer = "### Immediate actions & red flags\n- Repeat the ECG within 1 hour.\n- Reassess in 6 hours."
	assert strip_deferred_care(answer) == (answer, 0)
