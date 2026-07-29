"""
Balance + version + split the cleaned entity-contract dataset.

- Balancing: oversample examples containing under-represented entity
  types so no type is starved relative to the most common one.
- Versioning: writes to ml/data/<version>/ with a dataset_card.json
  recording counts, source files, and a content hash (so "v1" always
  means the same data).
- Split: stratified-ish train/val/test by entity-type presence.
  real_world_samples.jsonl is NEVER mixed into train/val — it stays a
  held-out human-labeled eval set only.

Run:
  python balance_and_split.py synthetic_dataset.clean.jsonl \
      --eval real_world_samples.clean.jsonl --version v1
"""

import argparse
import hashlib
import json
import random
from collections import defaultdict


def load_jsonl(path):
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def write_jsonl(examples, path):
    with open(path, "w") as f:
        for ex in examples:
            f.write(json.dumps(ex) + "\n")


def type_counts(examples):
    counts = defaultdict(int)
    for ex in examples:
        for ent in ex["entities"]:
            counts[ent["type"]] += 1
    return dict(counts)


# -----------------------------
# BALANCING
# -----------------------------
def balance_dataset(examples, min_ratio=0.5, seed=42):
    """
    Oversample (duplicate) examples containing rare entity types until
    each type has at least `min_ratio` * count(most common type).
    No-entity examples are left untouched (they're a separate control
    class, not a "type" to balance).
    """
    rnd = random.Random(seed)
    counts = type_counts(examples)
    if not counts:
        return examples, {}

    target = int(max(counts.values()) * min_ratio)
    by_type = defaultdict(list)
    for ex in examples:
        for ent in ex["entities"]:
            by_type[ent["type"]].append(ex)

    added = defaultdict(int)
    balanced = list(examples)
    for t, count in counts.items():
        if count >= target:
            continue
        pool = by_type[t]
        needed = target - count
        for _ in range(needed):
            balanced.append(rnd.choice(pool))
            added[t] += 1

    return balanced, dict(added)


# -----------------------------
# STRATIFIED-ISH SPLIT
# -----------------------------
def stratify_key(example):
    """Group by the set of entity types present (or 'NONE')."""
    types = sorted({e["type"] for e in example["entities"]})
    return "|".join(types) if types else "NONE"


def split_dataset(examples, ratios=(0.7, 0.15, 0.15), seed=42):
    rnd = random.Random(seed)
    groups = defaultdict(list)
    for ex in examples:
        groups[stratify_key(ex)].append(ex)

    train, val, test = [], [], []
    for key, group in groups.items():
        rnd.shuffle(group)
        n = len(group)
        n_train = int(n * ratios[0])
        n_val = int(n * ratios[1])
        train += group[:n_train]
        val += group[n_train:n_train + n_val]
        test += group[n_train + n_val:]

    rnd.shuffle(train)
    rnd.shuffle(val)
    rnd.shuffle(test)
    return train, val, test


# -----------------------------
# VERSIONING
# -----------------------------
def content_hash(examples):
    blob = json.dumps(examples, sort_keys=True).encode()
    return hashlib.sha256(blob).hexdigest()[:12]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("train_source", help="cleaned jsonl to balance/split into train/val/test")
    parser.add_argument("--eval", help="held-out human-labeled jsonl, copied as-is, never split", default=None)
    parser.add_argument("--version", default="v1")
    parser.add_argument("--min-ratio", type=float, default=0.5)
    args = parser.parse_args()

    examples = load_jsonl(args.train_source)
    balanced, added = balance_dataset(examples, min_ratio=args.min_ratio)
    train, val, test = split_dataset(balanced)

    out_dir = f"data/{args.version}"
    import os
    os.makedirs(out_dir, exist_ok=True)

    write_jsonl(train, f"{out_dir}/train.jsonl")
    write_jsonl(val, f"{out_dir}/val.jsonl")
    write_jsonl(test, f"{out_dir}/test.jsonl")

    eval_examples = []
    if args.eval:
        eval_examples = load_jsonl(args.eval)
        write_jsonl(eval_examples, f"{out_dir}/eval_holdout.jsonl")

    card = {
        "version": args.version,
        "source_file": args.train_source,
        "content_hash": content_hash(balanced),
        "pre_balance_count": len(examples),
        "post_balance_count": len(balanced),
        "examples_added_by_type": added,
        "pre_balance_type_counts": type_counts(examples),
        "post_balance_type_counts": type_counts(balanced),
        "split_sizes": {"train": len(train), "val": len(val), "test": len(test)},
        "eval_holdout_size": len(eval_examples),
        "eval_holdout_source": args.eval,
        "note": "eval_holdout is human-labeled real-world data; never used in train/val/test.",
    }
    with open(f"{out_dir}/dataset_card.json", "w") as f:
        json.dump(card, f, indent=2)

    print(json.dumps(card, indent=2))


if __name__ == "__main__":
    main()
