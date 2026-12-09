# Contract: Marked Differential (model ↔ code)

## Prompt input (user message)

The `describe_case(record)` text is followed by:

```text
Findings (cite by number):
F1. proximal muscle weakness
F2. red-brown urine
...
Library-suggested candidates (accept by ranking them, or list them in "rejected"):
- Acute Intermittent Porphyria
- Lead Toxicity
```

The candidates block is omitted when there are no library candidates.

## Model output (JSON schema, Ollama structured output)

```json
{
  "differential": [
    {"name": "string", "kind": "common|rare|cant_miss",
     "explains": [1, 2], "contradicts": [], "conflicting": ["string"]}
  ],
  "rejected": ["string"]
}
```

## Validation (code)

| Input | Handling |
|---|---|
| Fewer than 3 valid entries, a non-dict entry, an empty name, or an invalid kind | The whole differential is `[]` (as today). Retrieval falls back to the summary only. |
| A number outside 1..n, or not an int | Dropped. |
| The same number in both `explains` and `contradicts` | Kept in `contradicts` only. |
| `explains` or `contradicts` missing | Treated as `[]`. |
| No entry has any marks | The model's order is kept. |
| A library candidate that is neither ranked nor in `rejected` | Treated as rejected and logged. |
| `rejected` names that match no candidate | Ignored. |
| A ranked entry whose name matches a rejected one | The ranking wins and the name is removed from `rejected`. |

## Output

`DifferentialResult` (data-model.md). Entries are ranked by `rank_by_coverage`, at most 6.
