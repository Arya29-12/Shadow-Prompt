"""
Synthetic data generator for the sanitizer's entity contract.

Produces examples of the shape:
{
  "text": "...",
  "entities": [
    {"type": "EMAIL", "value": "...", "span": {"start": 0, "end": 0},
     "source_stage": "synthetic", "confidence": 1.0}
  ]
}

Design:
  1. Sentence templates      -> where entities can appear, with plain
                                 (no-entity) templates mixed in.
  2. Entity value generators -> one per frozen type (schema v1).
  3. Random substitution     -> fills template slots, records exact
                                 spans in the FINAL text (not the template).
  4. Dataset builder         -> controls the mix of single / multi /
                                 no-entity examples.
"""

import json
import random
import string
from datetime import date, timedelta

random.seed()  # non-deterministic; pass a seed to make() calls for repeatability


# -----------------------------
# 1. SENTENCE TEMPLATES
# -----------------------------
# Placeholders use {TYPE} or {TYPE:2} for a second distinct occurrence of
# the same type in one sentence (e.g. two emails in a CC line).
TEMPLATES_WITH_ENTITIES = [
    "Hi, my email is {EMAIL} and you can reach me at {PHONE}.",
    "Please CC {EMAIL} and {EMAIL:2} on this thread.",
    "My name is {PERSON_NAME}, student ID {STUDENT_ID}.",
    "Reference case {LEGAL_CASE_NO} was filed by {PERSON_NAME}.",
    "Ship the package to {ADDRESS}.",
    "Use API key {API_KEY} to authenticate the request.",
    "Patient was diagnosed with {MEDICAL_TERM} on {DOB}.",
    "Card ending in the number {CREDIT_CARD} was declined.",
    "The server at {IP_ADDRESS} rejected the connection from {PERSON_NAME}.",
    "Please verify the government ID {GOVT_ID} for {PERSON_NAME}.",
    "Contact {PERSON_NAME} at {EMAIL} or {PHONE} regarding case {LEGAL_CASE_NO}.",
    "I work at {ORG_NAME}, my employee ID is {STUDENT_ID}.",
    "Born on {DOB}, address on file: {ADDRESS}.",
    "Can you email the invoice to {EMAIL}? My phone is {PHONE} if needed.",
    "The API key {API_KEY} leaked in the logs from {IP_ADDRESS}.",
]

TEMPLATES_NO_ENTITIES = [
    "Can you help me write a poem about the ocean?",
    "What's the best way to learn Python in a month?",
    "Summarize the plot of this article for me.",
    "How do I center a div in CSS?",
    "Give me five ideas for a birthday party theme.",
    "Explain quantum entanglement like I'm five.",
    "What's a good recipe for weeknight dinners?",
    "Draft a professional out-of-office reply.",
    "Compare React and Vue for a small project.",
    "Write a short story about a lighthouse keeper.",
]


# -----------------------------
# 2. ENTITY VALUE GENERATORS
# One function per frozen type (see entity-label-schema.md, v1).
# -----------------------------
FIRST_NAMES = ["John", "Priya", "Wei", "Fatima", "Carlos", "Aisha", "Sofia", "Rahul", "Emma", "Kenji"]
LAST_NAMES = ["Doe", "Sharma", "Zhang", "Khan", "Rodriguez", "Ali", "Rossi", "Verma", "Smith", "Tanaka"]
DOMAINS = ["gmail.com", "yahoo.com", "outlook.com", "company.co", "university.edu"]
STREETS = ["Baker Street", "MG Road", "5th Avenue", "Park Lane", "Church Street"]
CITIES = ["Springfield", "Kolkata", "Austin", "Berlin", "Nairobi"]
CONDITIONS = ["Type 2 Diabetes", "Hypertension", "Asthma", "Migraine", "Seasonal Allergies"]
ORGS = ["Acme Corp", "Globex Inc", "Initech", "Umbrella LLC", "Wayne Enterprises"]


def gen_email():
    return f"{random.choice(FIRST_NAMES).lower()}.{random.choice(LAST_NAMES).lower()}{random.randint(1,99)}@{random.choice(DOMAINS)}"

def gen_phone():
    return "".join(random.choice(string.digits) for _ in range(10))

def gen_api_key():
    return "sk-" + "".join(random.choices(string.ascii_letters + string.digits, k=32))

def gen_person_name():
    return f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"

def gen_student_id():
    return f"STU-{random.randint(2018,2026)}-{random.randint(1000,9999)}"

def gen_legal_case_no():
    return f"CIV-{random.randint(2015,2026)}-{random.randint(1000,9999)}"

def gen_address():
    return f"{random.randint(1,999)} {random.choice(STREETS)}, {random.choice(CITIES)}"

def gen_dob():
    start = date(1950, 1, 1)
    end = date(2006, 12, 31)
    d = start + timedelta(days=random.randint(0, (end - start).days))
    return d.strftime("%d/%m/%Y")

def gen_govt_id():
    return f"{random.randint(100,999)}-{random.randint(10,99)}-{random.randint(1000,9999)}"

def gen_credit_card():
    return " ".join("".join(random.choice(string.digits) for _ in range(4)) for _ in range(4))

def gen_ip_address():
    return ".".join(str(random.randint(0, 255)) for _ in range(4))

def gen_medical_term():
    return random.choice(CONDITIONS)

def gen_org_name():
    return random.choice(ORGS)


ENTITY_GENERATORS = {
    "EMAIL": gen_email,
    "PHONE": gen_phone,
    "API_KEY": gen_api_key,
    "PERSON_NAME": gen_person_name,
    "STUDENT_ID": gen_student_id,
    "LEGAL_CASE_NO": gen_legal_case_no,
    "ADDRESS": gen_address,
    "DOB": gen_dob,
    "GOVT_ID": gen_govt_id,
    "CREDIT_CARD": gen_credit_card,
    "IP_ADDRESS": gen_ip_address,
    "MEDICAL_TERM": gen_medical_term,
    "ORG_NAME": gen_org_name,
}


# -----------------------------
# 3. RANDOM SUBSTITUTION
# -----------------------------
import re

PLACEHOLDER_RE = re.compile(r"\{([A-Z_]+)(?::\d+)?\}")


def fill_template(template: str) -> dict:
    """
    Replace every {TYPE} / {TYPE:n} slot with a freshly generated value,
    tracking exact spans in the resulting text.
    Returns {"text": ..., "entities": [...]}.
    """
    entities = []
    result = []
    cursor = 0

    for match in PLACEHOLDER_RE.finditer(template):
        # copy the literal text before this placeholder
        result.append(template[cursor:match.start()])

        entity_type = match.group(1)
        generator = ENTITY_GENERATORS.get(entity_type)
        if generator is None:
            # unknown type in a template is a template bug, not a runtime skip
            raise KeyError(f"No generator registered for type '{entity_type}'")

        value = generator()
        start = sum(len(s) for s in result)
        result.append(value)
        end = start + len(value)

        entities.append({
            "type": entity_type,
            "value": value,
            "span": {"start": start, "end": end},
            "source_stage": "synthetic",
            "confidence": 1.0,
        })

        cursor = match.end()

    result.append(template[cursor:])
    text = "".join(result)

    entities.sort(key=lambda e: e["span"]["start"])
    return {"text": text, "entities": entities}


def make_no_entity_example() -> dict:
    return {"text": random.choice(TEMPLATES_NO_ENTITIES), "entities": []}


def make_entity_example() -> dict:
    template = random.choice(TEMPLATES_WITH_ENTITIES)
    return fill_template(template)


# -----------------------------
# 4. DATASET BUILDER
# Controls the mix: single-entity, multi-entity, no-entity.
# -----------------------------
def generate_dataset(n: int, no_entity_ratio: float = 0.2, seed: int = None) -> list:
    if seed is not None:
        random.seed(seed)

    n_no_entity = int(n * no_entity_ratio)
    n_with_entity = n - n_no_entity

    examples = [make_no_entity_example() for _ in range(n_no_entity)]
    examples += [make_entity_example() for _ in range(n_with_entity)]

    random.shuffle(examples)
    return examples


def dataset_stats(examples: list) -> dict:
    total = len(examples)
    no_entity = sum(1 for e in examples if len(e["entities"]) == 0)
    single = sum(1 for e in examples if len(e["entities"]) == 1)
    multi = sum(1 for e in examples if len(e["entities"]) > 1)
    type_counts = {}
    for e in examples:
        for ent in e["entities"]:
            type_counts[ent["type"]] = type_counts.get(ent["type"], 0) + 1
    return {
        "total": total,
        "no_entity": no_entity,
        "single_entity": single,
        "multi_entity": multi,
        "type_counts": type_counts,
    }


if __name__ == "__main__":
    dataset = generate_dataset(n=200, no_entity_ratio=0.2, seed=42)

    out_path = "synthetic_dataset.jsonl"
    with open(out_path, "w") as f:
        for example in dataset:
            f.write(json.dumps(example) + "\n")

    stats = dataset_stats(dataset)
    print(f"Wrote {stats['total']} examples to {out_path}")
    print(f"  no-entity:    {stats['no_entity']}")
    print(f"  single-entity:{stats['single_entity']}")
    print(f"  multi-entity: {stats['multi_entity']}")
    print("  type distribution:")
    for t, c in sorted(stats["type_counts"].items()):
        print(f"    {t}: {c}")
