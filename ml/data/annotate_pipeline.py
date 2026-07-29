"""
Pipeline: validate -> clean (edge cases) -> convert to BIO/IOB.

Input:  JSONL files in entity-contract format {text, entities[]}
Output:
  - validation_report.json  (what was wrong, per file)
  - <name>.clean.jsonl       (fixed entity-contract data)
  - <name>.bio.txt           (CoNLL-style BIO tagging, one token per line)

Run:
  python annotate_pipeline.py synthetic_dataset.jsonl real_world_samples.jsonl
"""

import json
import re
import sys

FROZEN_TYPES = {
    "EMAIL", "PHONE", "API_KEY", "PERSON_NAME", "STUDENT_ID",
    "LEGAL_CASE_NO", "ADDRESS", "DOB", "GOVT_ID", "CREDIT_CARD",
    "IP_ADDRESS", "MEDICAL_TERM", "ORG_NAME", "CUSTOM",
}

# When two entities overlap, the one earlier in this list wins.
# Rationale: structured/high-precision types (EMAIL, API_KEY, etc.)
# should win over broader types (PERSON_NAME, ORG_NAME) that might
# incidentally overlap them (e.g. a name embedded in an email).
TYPE_PRIORITY = [
    "EMAIL", "API_KEY", "CREDIT_CARD", "GOVT_ID", "IP_ADDRESS",
    "STUDENT_ID", "LEGAL_CASE_NO", "PHONE", "DOB",
    "ADDRESS", "MEDICAL_TERM", "ORG_NAME", "PERSON_NAME", "CUSTOM",
]


# -----------------------------
# VALIDATION + EDGE-CASE CLEANUP
# -----------------------------
def validate_and_clean(example: dict, report: dict) -> dict:
    text = example["text"]
    fixed_entities = []

    for ent in example.get("entities", []):
        issues = []

        # 1. unknown / non-frozen type
        if ent["type"] not in FROZEN_TYPES:
            report["unknown_type"] += 1
            continue  # drop: can't annotate an unfrozen label

        # 2. empty or whitespace-only value
        if not ent["value"] or not ent["value"].strip():
            report["empty_value"] += 1
            continue

        start, end = ent["span"]["start"], ent["span"]["end"]
        extracted = text[start:end] if 0 <= start <= end <= len(text) else None

        # 3. off-by-one / drifted span -> try to relocate by search
        if extracted != ent["value"]:
            idx = text.find(ent["value"])
            if idx == -1:
                report["unrecoverable_span"] += 1
                continue  # value doesn't exist in text at all -> drop
            start, end = idx, idx + len(ent["value"])
            report["span_drift_fixed"] += 1

        # 4. trailing punctuation accidentally included
        while end > start and text[end - 1] in ".,;:!?)":
            end -= 1
            report["trailing_punct_trimmed"] += 1
        value = text[start:end]
        if not value:
            report["empty_value"] += 1
            continue

        fixed_entities.append({
            **ent,
            "value": value,
            "span": {"start": start, "end": end},
        })

    # 5. duplicate entities at the exact same span
    seen_spans = set()
    deduped = []
    for ent in fixed_entities:
        key = (ent["span"]["start"], ent["span"]["end"], ent["type"])
        if key in seen_spans:
            report["duplicate_span_dropped"] += 1
            continue
        seen_spans.add(key)
        deduped.append(ent)

    # 6. overlapping spans -> resolve via TYPE_PRIORITY (keep higher-priority; drop the loser)
    deduped.sort(key=lambda e: e["span"]["start"])
    resolved = []
    for ent in deduped:
        conflict_idx = None
        for i, kept in enumerate(resolved):
            if ent["span"]["start"] < kept["span"]["end"] and ent["span"]["end"] > kept["span"]["start"]:
                conflict_idx = i
                break
        if conflict_idx is None:
            resolved.append(ent)
            continue

        report["overlap_resolved"] += 1
        kept = resolved[conflict_idx]
        kept_rank = TYPE_PRIORITY.index(kept["type"]) if kept["type"] in TYPE_PRIORITY else len(TYPE_PRIORITY)
        new_rank = TYPE_PRIORITY.index(ent["type"]) if ent["type"] in TYPE_PRIORITY else len(TYPE_PRIORITY)
        if new_rank < kept_rank:
            resolved[conflict_idx] = ent  # new entity wins, drop the old

    resolved.sort(key=lambda e: e["span"]["start"])
    return {"text": text, "entities": resolved}


def validate_dataset(examples: list) -> tuple:
    report = {
        "total_examples": len(examples),
        "unknown_type": 0,
        "empty_value": 0,
        "unrecoverable_span": 0,
        "span_drift_fixed": 0,
        "trailing_punct_trimmed": 0,
        "duplicate_span_dropped": 0,
        "overlap_resolved": 0,
    }
    cleaned = [validate_and_clean(ex, report) for ex in examples]
    return cleaned, report


# -----------------------------
# BIO / IOB CONVERSION
# -----------------------------
TOKEN_RE = re.compile(r"\w+|[^\w\s]", re.UNICODE)


def tokenize_with_spans(text: str) -> list:
    """Return [(token_text, start, end), ...]."""
    return [(m.group(0), m.start(), m.end()) for m in TOKEN_RE.finditer(text)]


def to_bio(example: dict) -> list:
    """Return list of (token, tag) for one example, CoNLL-style."""
    tokens = tokenize_with_spans(example["text"])
    entities = sorted(example["entities"], key=lambda e: e["span"]["start"])

    tagged = []
    for tok, tok_start, tok_end in tokens:
        tag = "O"
        for ent in entities:
            e_start, e_end = ent["span"]["start"], ent["span"]["end"]
            if tok_start >= e_start and tok_end <= e_end:
                tag = f"B-{ent['type']}" if tok_start == e_start else f"I-{ent['type']}"
                break
        tagged.append((tok, tag))
    return tagged


def write_bio_file(examples: list, path: str):
    with open(path, "w") as f:
        for ex in examples:
            for tok, tag in to_bio(ex):
                f.write(f"{tok}\t{tag}\n")
            f.write("\n")  # blank line separates sentences (CoNLL convention)


# -----------------------------
# MAIN
# -----------------------------
def process_file(path: str, full_report: dict):
    with open(path) as f:
        examples = [json.loads(line) for line in f if line.strip()]

    cleaned, report = validate_dataset(examples)
    full_report[path] = report

    base = path.rsplit(".", 1)[0]

    clean_path = f"{base}.clean.jsonl"
    with open(clean_path, "w") as f:
        for ex in cleaned:
            f.write(json.dumps(ex) + "\n")

    bio_path = f"{base}.bio.txt"
    write_bio_file(cleaned, bio_path)

    print(f"{path}: {report}")
    print(f"  -> {clean_path}")
    print(f"  -> {bio_path}")


if __name__ == "__main__":
    paths = sys.argv[1:]
    if not paths:
        print("Usage: python annotate_pipeline.py <file1.jsonl> [file2.jsonl ...]")
        sys.exit(1)

    full_report = {}
    for p in paths:
        process_file(p, full_report)

    with open("validation_report.json", "w") as f:
        json.dump(full_report, f, indent=2)
    print("\nFull report written to validation_report.json")
