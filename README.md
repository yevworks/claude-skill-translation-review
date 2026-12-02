# translation-review

An [Agent Skill](https://agentskills.io) for reviewing translations in languages you cannot read.
Works with any agent that reads `SKILL.md` skills: Claude Code, Cursor, OpenAI
Codex, GitHub Copilot, Gemini CLI and others. The script itself is plain Python
and runs without any agent.

Most localization bugs are not bad prose. They are a **number, a unit, a
placeholder or a product name that changed meaning** — and a machine settles
those exhaustively, for free. This skill does that first, then hands a reader
only what is left, ranked by what an error would cost.

## Install

Clone it into a folder named `translation-review`. The folder name must match
the skill's `name`, so do not keep the repository's default folder name.

```bash
# Shared location, read by Cursor, Codex and other agents
git clone https://github.com/yevgavrikov/claude-skill-translation-review \
  ~/.agents/skills/translation-review

# Claude Code (Cursor reads this folder too)
git clone https://github.com/yevgavrikov/claude-skill-translation-review \
  ~/.claude/skills/translation-review
```

For one project only, clone into `.agents/skills/translation-review` (or
`.claude/skills/`, `.cursor/skills/`) inside that repository. Each agent's docs
list the folders it reads.

Then ask the agent to "review the translations".

Python 3.9+, no dependencies, no API key, no network.

## Use directly

```bash
# Flutter ARB files (app_<locale>.arb)
python3 scripts/extract.py --arb lib/l10n --locales de,es,fr,it,ru,he

# A directory of flat JS locale objects (<locale>.js)
python3 scripts/extract.py --js src/i18n/locales --locales de,fr,ja
```

Paths are relative to where you run it; from your project, call the script by
its full path inside the skill folder. On Windows use `python` if `python3` is
not on PATH.

Outputs `mechanical-findings.md` (fix these first — no judgement required) and
`judge-batch.md` (pairs to read, ranked by consequence).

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
