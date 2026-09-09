---
name: translation-review
description: "Review translations you cannot natively read. Use when the user asks to 'check the translations', 'review the Russian/Hebrew/German strings', 'are the translations any good', worries that machine translation shipped unreviewed, adds a locale, or wants a gate on ARB/i18n files. Also use before a release that touches rider-facing copy in more than one language."
metadata:
  version: 1.0.0
---

# Translation review without a native speaker

Most localization bugs are not bad prose. They are a **number, a unit, a
placeholder or a product name that changed meaning** — and those are settled by
a machine, exhaustively, for free. Do that first. Reserve reading for what is
left.

The failure this skill exists to prevent is not "the German is clumsy". It is a
rider being told the wrong service interval in their own language.

## Run it

```bash
# Flutter ARB
python3 scripts/extract.py --arb lib/l10n --locales de,es,fr,it,ru,he

# A JS locale directory (flat "key": "value" objects)
python3 scripts/extract.py --js site/src/i18n/locales --prefix moto.

# Narrow the judge batch
python3 scripts/extract.py --arb lib/l10n --limit 60 --out /tmp/review
```

Two files come out:

| file | what it is |
|---|---|
| `mechanical-findings.md` | Settled without judgement. **Fix these first.** |
| `judge-batch.md` | Pairs ranked by what an error would COST, for you to read |

## Stage 1 — what the script settles

Exhaustive, deterministic, no API:

- **Key parity.** A key present in the source and missing in a locale ships as
  English and nothing warns. Most repos have no gate for this — check before
  assuming one exists.
- **Placeholder parity** (`{count}`, `{bike}`). A dropped placeholder renders
  literally or throws at runtime.
- **Markup parity** (`<strong>`, `<br>`).
- **Digits.** Compared with grouping and decimal marks stripped, so `12,000`
  and `12.000` match — locales legitimately re-punctuate numbers; what must not
  change is the digits. A check that flagged every correct translation would be
  switched off within a week.
- **Latin unit tokens in non-Latin prose.** A bare `km` inside Russian or
  Hebrew almost always means the unit was never localized.
- **Untranslated copies** and **length outliers** (truncation, padding).

## Stage 2 — what you judge

Read `judge-batch.md` and report findings in MQM terms — the industry standard,
and useful because it produces a **list of errors, not a score**:

| type | ask |
|---|---|
| **Mistranslation** | Does it say something the source does not? |
| **Omission / addition** | Is a condition, unit or qualifier missing or invented? |
| **Terminology** | Is the app's own vocabulary used consistently? A part name must match the name used elsewhere in that locale. |
| **Register** | Does it address the reader the way the rest of the app does (du/Sie, tú/usted)? |
| **Grammar / fluency** | Would a native reader stumble? |

Severity: **critical** (changes what a user would DO), **major** (misleads),
**minor** (reads awkwardly). Rank critical first — a wrong interval outranks a
clumsy sentence every time.

The batch is ranked by CONSEQUENCE, not by likelihood of error: strings
carrying numbers, placeholders, units, or safety/data vocabulary
(`overdue`, `replace`, `delete`, `backup`) sort first. A reviewer handed 40
ranked suspects reads all 40; a reviewer handed 9,000 pairs reads none of them
carefully.

## Rules that keep this honest

- **Never report a whole locale as "fine".** You did not read it all. Report
  what you checked and what you did not.
- **A number in prose is data.** If the source says an interval, the
  translation must carry the same figure. Do not accept a rounded or
  "localized" quantity.
- **Do not silently rewrite.** Propose the corrected string and say what was
  wrong with the original; the owner decides.
- **Say when you are unsure.** For a language you handle weakly, saying
  "flagged, needs a speaker" is worth more than a confident guess — an
  unreliable review that reads as authoritative is worse than no review.
- **Mark unreviewed copy in the file.** If the repo has a convention (a header
  comment, a `DRAFT` marker), follow it. If it does not, propose one rather
  than leaving machine output indistinguishable from reviewed copy.
- **Stage 1 findings are not opinions.** A placeholder mismatch is a bug. Do
  not soften it into a suggestion.

## Wiring it as a gate

Stage 1 is cheap enough to run in CI. Exit non-zero on any CRITICAL and you
have a real gate for the class that actually ships:

```bash
python3 scripts/extract.py --arb lib/l10n --out build/i18n
grep -q '\[CRITICAL\]' build/i18n/mechanical-findings.md && exit 1
```

Add `pub get`/`npm install` before it if the locale files are generated.
