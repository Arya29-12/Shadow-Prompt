# Entity Label Schema

Frozen `type` values for the entity contract. All detectors (regex, NER, LLM, enterprise policy) MUST emit one of these — no ad-hoc types. Adding a new type requires a schema version bump, not a silent addition.

## Schema version: v1

| Type | Description | Example | Reversible? |
|---|---|---|---|
| `EMAIL` | Email address | `john@gmail.com` | Yes |
| `PHONE` | Phone number, any format | `9876543210`, `+1-555-0102` | Yes |
| `API_KEY` | Secret/API key/token | `sk-abc123...` | Yes |
| `PERSON_NAME` | Full or partial human name | `John Doe` | Yes |
| `STUDENT_ID` | Institutional student/employee ID | `STU-2024-0091` | Yes |
| `LEGAL_CASE_NO` | Court/legal case reference number | `CIV-2023-4471` | Yes |
| `ADDRESS` | Physical/mailing address | `221B Baker Street` | Yes |
| `DOB` | Date of birth | `14/02/1998` | Yes |
| `GOVT_ID` | National ID / SSN / passport / Aadhaar etc. | `123-45-6789` | Yes |
| `CREDIT_CARD` | Payment card number | `4111 1111 1111 1111` | Yes |
| `IP_ADDRESS` | IPv4/IPv6 | `192.168.1.1` | Yes |
| `MEDICAL_TERM` | Diagnosis, medication, condition | `Type 2 Diabetes` | Yes |
| `ORG_NAME` | Company/institution name (when policy-sensitive) | `Acme Corp` | Yes |
| `CUSTOM` | Enterprise-policy-defined, must carry `custom_label` field | — | Yes |

**Rules:**
- Types are `UPPER_SNAKE_CASE`, singular, stable across releases.
- `CUSTOM` is the only escape hatch for enterprise policies; it must include a `custom_label` string so it doesn't collide silently with future frozen types.
- Placeholder format stays `[<TYPE>_<n>]` (e.g. `[STUDENT_ID_1]`), assigned by the sanitizer, never the detector.
- Deprecating a type: mark it `deprecated` in this table, keep restore-compatibility for one release, never delete/reuse the string.

---

# Annotation Guidelines

For anyone (human annotator or future NER/LLM detector) labeling entities.

## General principles
1. **Span = minimum sufficient text.** Tag only what's needed to identify the entity — no surrounding words, punctuation, or labels (e.g. tag `john@gmail.com`, not `email: john@gmail.com`).
2. **Prefer precision over recall** for irreversible types (nothing here should be — all types must be reversible/restorable). If a detector can't confidently place a boundary, don't tag it; false negatives are safer than corrupting the sanitized text.
3. **One entity = one span.** Don't merge adjacent distinct entities (e.g. `John Doe, 9876543210` → two entities: `PERSON_NAME` + `PHONE`, not one combined span).
4. **Case- and format-insensitive detection, case-preserving span.** Tag the entity as it literally appears in text, don't normalize casing/formatting before restore.

## Per-type boundary rules

- **EMAIL** — full address including subdomain; exclude trailing punctuation (`.`, `,`) even if regex greedily grabs it.
- **PHONE** — include country code/formatting chars (`+`, `-`, spaces) only if part of a single contiguous token; don't tag isolated 4-digit extensions as PHONE.
- **API_KEY** — tag the full token including prefix (`sk-`, `ghp_`, etc.); don't tag generic-looking 20+ char alphanumeric strings unless they match a known key-prefix pattern (avoid false positives on hashes/UUIDs).
- **PERSON_NAME** — tag full name as written. Ambiguous case: a name that's also a common word (e.g. "Grace", "Will") — only tag if surrounding context (capitalization + sentence structure) indicates proper noun usage.
- **STUDENT_ID / LEGAL_CASE_NO** — tag the full alphanumeric code including institution-specific prefixes/dashes; don't split prefix and number into separate entities.
- **ADDRESS** — tag the smallest span that is not usable without the rest (i.e. if street + city + zip appear together as one logical block, tag as one ADDRESS entity, not three). If only a standalone city name appears with no other address context, do NOT tag (too ambiguous, high false-positive risk).
- **DOB** — only tag dates in a context implying birth date (e.g. near "DOB", "born on"); a bare date elsewhere in text is NOT a DOB entity.
- **GOVT_ID / CREDIT_CARD** — tag full number including separators; validate against checksum (Luhn for cards) where feasible before tagging, to reduce false positives on random digit strings.
- **IP_ADDRESS** — tag full IPv4/IPv6 literal; exclude version numbers or non-IP dotted strings (e.g. `192.168` alone, or software versions like `1.2.3.4-beta` should not false-positive — validate octet ranges).
- **MEDICAL_TERM** — tag only explicit diagnosis/medication/condition names, not general health discussion ("feeling tired" ≠ entity).
- **ORG_NAME** — only tag when the organization is itself the sensitive element (e.g. naming a client in a confidential context), not for well-known public entities mentioned incidentally.
- **CUSTOM** — annotator/detector must supply `custom_label`; boundary rules defined per-policy in a separate policy doc, not here.

## Ambiguous / edge cases
- **Overlapping entities** (e.g. a name that's part of an email, `john.doe@x.com`): tag the outer/more specific type only (EMAIL), don't double-tag PERSON_NAME inside it.
- **Redacted/partial data already masked upstream** (e.g. `***-**-6789`): do not re-tag; treat as already sanitized, skip.
- **Low-confidence matches**: attach `confidence < 1.0` rather than omitting or force-including; let sanitize() or a downstream policy decide the confidence threshold for masking — annotation guidelines don't hardcode a cutoff.
- **Multi-language / transliterated names**: tag PERSON_NAME regardless of script; don't restrict to Latin characters.
- **Nested policy conflicts** (e.g. text is both a STUDENT_ID and matches a GOVT_ID pattern): prefer the more specific/contextual type; when truly ambiguous, tag both as separate overlapping entities and let sanitize() resolve by priority order (to be defined in sanitizer config, not here).
