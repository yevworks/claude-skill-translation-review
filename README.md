# translation-review

A Claude Code skill for reviewing translations in languages you cannot read.

Most localization bugs are not bad prose. They are a **number, a unit, a
placeholder or a product name that changed meaning** — and a machine settles
those exhaustively, for free. This skill does that first, then hands a reader
only what is left, ranked by what an error would cost.

## Install

```bash
git clone https://github.com/yevgavrikov/claude-skill-translation-review \
  ~/.claude/skills/translation-review
```

Claude Code picks it up automatically. Ask it to "review the translations" and
it will run.

## Use directly

```bash
# Flutter ARB files
python3 scripts/extract.py --arb lib/l10n --locales de,es,fr,it,ru,he

# A directory of flat JS locale objects
python3 scripts/extract.py --js site/src/i18n/locales --prefix moto.
```

Outputs `mechanical-findings.md` (fix these first — no judgement required) and
`judge-batch.md` (pairs to read, ranked by consequence).

Python 3.9+, no dependencies, no API key, no network.

## What stage 1 catches

- **Key parity** — a key missing from a locale ships as English and most repos
  have no gate for it
- **Placeholder and markup parity** — a dropped `{count}` renders literally or
  throws
- **Digits** — compared with grouping and decimal marks stripped, so `12,000`
  and `12.000` match
- **Latin unit tokens in non-Latin prose** — a bare `km` in Russian or Hebrew
  almost always means the unit was never localized
- **Untranslated copies** and **length outliers**

## ICU plurals

Category bodies are **not** compared across languages, and this was learned the
hard way. Comparing them produced 104 CRITICAL findings on a real 9,006-pair
corpus, of which every one sampled was a correct translation:

- `=0{ready}` / `=0{fertig}` read as placeholders `{ready}` and `{fertig}`
- English `=1{1 item}` hardcodes a literal `1`; Russian's `one{{count} вещь}`
  correctly does not, so the digit sets never matched — Russian has four plural
  categories where English has two, and that is a property of the language

After the fix: 18 findings, 3 of them real. A check that flags correct work
gets switched off, and takes the true positives with it.

## Why not just ask an LLM to check everything

You can, and it will produce something for all 9,000 pairs. A reviewer handed
9,000 strings reads none of them carefully. The mechanical stage is
*exhaustive* where a reader cannot be, and the ranking spends attention where an
error reaches a real decision — a wrong service interval outranks a clumsy
sentence.

Stage 2 uses MQM (Multidimensional Quality Metrics), the industry standard,
because it yields a **list of errors** rather than a score you cannot act on.

## As a CI gate

```bash
python3 scripts/extract.py --arb lib/l10n --out build/i18n
grep -q '\[CRITICAL\]' build/i18n/mechanical-findings.md && exit 1
```

## License

MIT
