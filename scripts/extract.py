#!/usr/bin/env python3
"""Build a translation-review corpus and run the checks a machine can settle.

Two stages, deliberately in this order:

  1. MECHANICAL. Placeholder parity, digits, unit tokens, untranslated copies,
     length outliers. Free, deterministic, no judgement, no API. This stage
     catches the class that actually ships bugs - a figure or a unit that
     survived into a locale wrong - and it catches it EXHAUSTIVELY.

  2. TRIAGE for a judge. Whatever stage 1 cannot settle is ranked and batched
     so a reader (the model running the skill) reviews the strings most likely
     to be wrong, rather than 9,000 pairs in file order.

Stage 1 is the point. A reviewer who reads 9,000 strings reads none of them
carefully; a reviewer handed 40 ranked suspects reads all 40.

Usage:
    extract.py --arb lib/l10n --locales de,es,fr,it,ru,he
    extract.py --js  ../loam/site-astro/src/i18n/locales --prefix moto.
    extract.py --arb lib/l10n --out /tmp/review --limit 60
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
import unicodedata

# ---------------------------------------------------------------- extraction

def load_arb(d: pathlib.Path, loc: str) -> dict[str, str]:
    """ARB: keys starting with @ are metadata, not strings."""
    p = d / f'app_{loc}.arb'
    if not p.exists():
        return {}
    raw = json.loads(p.read_text(encoding='utf-8'))
    return {k: v for k, v in raw.items()
            if not k.startswith('@') and isinstance(v, str)}


def load_js(d: pathlib.Path, loc: str) -> dict[str, str]:
    """A locale .js exporting a flat object literal of "key": "value" pairs.

    Parsed with a regex rather than a JS engine on purpose: the files are
    generated-flat by convention, and a parser dependency would put this script
    behind an install step. If a file ever stops being flat this returns fewer
    keys rather than wrong ones - and the parity report below makes that loud.
    """
    p = d / f'{loc}.js'
    if not p.exists():
        return {}
    text = p.read_text(encoding='utf-8')
    out: dict[str, str] = {}
    for m in re.finditer(r'^\s*"((?:[^"\\]|\\.)*)"\s*:\s*"((?:[^"\\]|\\.)*)"\s*,?\s*$',
                         text, re.M):
        key = json.loads(f'"{m.group(1)}"')
        val = json.loads(f'"{m.group(2)}"')
        out[key] = val
    return out


# ------------------------------------------------------------ mechanical checks

PLACEHOLDER = re.compile(r'\{[A-Za-z_][A-Za-z0-9_]*\}')

# ICU plural/select: `{count, plural, =1{...} other{...}}`. The ARGUMENT is
# `count`; `one/few/many/other` are CATEGORIES, and which ones exist is a
# property of the language, not of the translation. Russian correctly has four
# where English has two, so comparing raw placeholder occurrences or literal
# `=1` digits marks every correct Slavic plural as broken.
#
# Found on the first real run: 104 CRITICAL findings, of which every one
# sampled was a correct translation. A check that flags correct work is worse
# than no check - it gets switched off, and takes the true positives with it.
ICU_ARG = re.compile(r'\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*,\s*(?:plural|select|selectordinal)\s*,')
ICU_SELECTOR = re.compile(r'(?:^|[\s{])=\d+\s*\{')
ICU_ANY = re.compile(r'\{\s*[A-Za-z_][A-Za-z0-9_]*\s*,\s*(?:plural|select|selectordinal)\s*,')
TAG = re.compile(r'</?[a-zA-Z][^>]*>')
DIGITS = re.compile(r'\d[\d.,  ]*\d|\d')

# Latin unit tokens that must NOT survive verbatim into a non-Latin script.
# The list is the app's own units; a token here in ru/he is the exact defect
# this repo shipped twice (a units picker reading "(km)" in Russian).
LATIN_UNITS = re.compile(r'(?<![A-Za-z])(km|mi|mph|kmh|km/h|h|ml|mm|kg|psi|bar)(?![A-Za-z])')

NON_LATIN_LOCALES = {'ru', 'he', 'uk', 'bg', 'el', 'ar', 'fa', 'zh', 'ja', 'ko'}


def script_of(s: str) -> set[str]:
    """Which scripts a string actually uses, ignoring digits and punctuation."""
    out = set()
    for ch in s:
        if not ch.isalpha():
            continue
        try:
            name = unicodedata.name(ch)
        except ValueError:
            continue
        out.add(name.split()[0])
    return out


def norm_numbers(s: str) -> list[str]:
    """Digit runs with grouping/decimal marks stripped, so 12,000 == 12.000.

    Locales legitimately regroup and re-punctuate numbers; what must NOT change
    is the DIGITS. Comparing raw substrings would flag every correct
    translation, which is how a check gets switched off.
    """
    return sorted(re.sub(r'[^\d]', '', m) for m in DIGITS.findall(s))


def check_pair(key: str, src: str, tgt: str, loc: str) -> list[tuple[str, str]]:
    """Return (severity, message) for everything mechanically wrong."""
    problems: list[tuple[str, str]] = []

    # Compare the SET of argument names, not their occurrence counts: a locale
    # with more plural categories repeats `{count}` more often and is correct.
    def args(s_: str) -> set[str]:
        return set(m.strip('{}') for m in PLACEHOLDER.findall(s_)) | set(ICU_ARG.findall(s_))

    # An ICU form's CATEGORY BODIES are not comparable across languages, and
    # trying cost two rounds of false positives before this was accepted:
    #   - `=0{ready}` / `=0{fertig}` read as placeholders `{ready}`/`{fertig}`
    #   - English `=1{1 item}` hardcodes a literal "1"; Russian's `one{{count}
    #     вещь}` correctly does not, so the digit sets never match
    # Both were CORRECT translations. So for an ICU string this compares the
    # top-level ARGUMENT NAMES only and leaves the rest to a reader - which is
    # the honest boundary of what a regex can settle here.
    is_icu = bool(ICU_ANY.search(src) or ICU_ANY.search(tgt))

    src_ph, tgt_ph = (set(ICU_ARG.findall(src)), set(ICU_ARG.findall(tgt))) \
        if is_icu else (args(src), args(tgt))
    if src_ph != tgt_ph:
        missing, added = sorted(src_ph - tgt_ph), sorted(tgt_ph - src_ph)
        problems.append(('CRITICAL',
                         f'placeholder ARGUMENTS differ - missing {missing}, '
                         f'unexpected {added}: a missing one renders literally or throws'))

    src_tags, tgt_tags = sorted(TAG.findall(src)), sorted(TAG.findall(tgt))
    if src_tags != tgt_tags:
        problems.append(('MAJOR', f'markup differs: {src_tags} vs {tgt_tags}'))

    # Strip ICU selectors before comparing digits, for the same reason.
    src_n, tgt_n = ICU_SELECTOR.sub('{', src), ICU_SELECTOR.sub('{', tgt)
    if not is_icu and norm_numbers(src_n) != norm_numbers(tgt_n):
        problems.append(('CRITICAL',
                         f'digits changed: {norm_numbers(src_n)} vs {norm_numbers(tgt_n)}'))

    if loc in NON_LATIN_LOCALES:
        # A Latin unit token inside otherwise non-Latin prose.
        #
        # PLACEHOLDERS ARE STRIPPED FIRST, and this is not a detail: a
        # placeholder is very often NAMED after the unit it carries - `{km}`,
        # `{mm}`, `{hours}` - so scanning the raw string reports every correct
        # translation of `"{km} (default)"` as a defect. Measured on a real
        # corpus: 16 of 38 hits were placeholder names. The remaining 22 were
        # genuine (`Введите толщину в mm` for `в мм`), and they are exactly the
        # ones that would have been lost if this check had been switched off
        # for crying wolf.
        outside_tags = PLACEHOLDER.sub(' ', TAG.sub(' ', tgt))
        hits = set(LATIN_UNITS.findall(outside_tags))
        if hits and script_of(outside_tags) - {'LATIN'}:
            problems.append(('MAJOR',
                             f'Latin unit token(s) {sorted(hits)} in {loc} prose '
                             '- the unit was probably not localized'))

    if src.strip() and src.strip() == tgt.strip() and len(src.split()) > 2:
        problems.append(('MINOR', 'identical to English - untranslated?'))

    if src.strip() and tgt.strip():
        ratio = len(tgt) / max(len(src), 1)
        if ratio > 2.5 or ratio < 0.4:
            problems.append(('MINOR',
                             f'length ratio {ratio:.1f}x - truncation or padding?'))

    return problems


# ------------------------------------------------------------------- triage

def suspicion(src: str) -> int:
    """How much a pair would COST if mistranslated. Higher sorts first.

    Not 'how likely is it wrong' - that is what the judge decides. This ranks
    by consequence, so a reviewer with limited attention spends it where an
    error would reach a rider's maintenance decision.
    """
    score = 0
    if DIGITS.search(src):
        score += 5                       # a number a rider might act on
    if PLACEHOLDER.search(src):
        score += 4                       # runtime-substituted, easy to break
    if LATIN_UNITS.search(src):
        score += 4                       # unit that must localize
    if any(w in src.lower() for w in
           ('overdue', 'due', 'replace', 'service', 'wear', 'brake', 'oil',
            'unknown', 'never', 'delete', 'permanent', 'backup', 'restore')):
        score += 3                       # safety- or data-bearing vocabulary
    if len(src) > 200:
        score += 1
    return score


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--arb', type=pathlib.Path, help='directory of app_<loc>.arb')
    ap.add_argument('--js', type=pathlib.Path, help='directory of <loc>.js locales')
    ap.add_argument('--locales', default='de,es,fr,it,ru,he')
    ap.add_argument('--source', default='en')
    ap.add_argument('--prefix', default='', help='only keys starting with this')
    ap.add_argument('--limit', type=int, default=40,
                    help='pairs per locale in the judge batch')
    ap.add_argument('--out', type=pathlib.Path, default=pathlib.Path('.'))
    a = ap.parse_args()

    if not a.arb and not a.js:
        ap.error('need --arb or --js')
    load = (lambda l: load_arb(a.arb, l)) if a.arb else (lambda l: load_js(a.js, l))

    src = {k: v for k, v in load(a.source).items() if k.startswith(a.prefix)}
    if not src:
        print(f'error: no source strings for {a.source!r} with prefix {a.prefix!r}',
              file=sys.stderr)
        return 1

    a.out.mkdir(parents=True, exist_ok=True)
    findings: list[str] = []
    batches: list[str] = []
    n_checked = 0
    n_flagged = 0

    for loc in a.locales.split(','):
        tgt = {k: v for k, v in load(loc).items() if k.startswith(a.prefix)}

        missing = sorted(set(src) - set(tgt))
        extra = sorted(set(tgt) - set(src))
        # PARITY IS ITS OWN FINDING. No gate in either repo checks it, so a key
        # present in en and missing elsewhere ships silently as English.
        if missing:
            findings.append(f'## {loc}: {len(missing)} keys MISSING (fall back to English)\n'
                            + '\n'.join(f'  - {k}' for k in missing[:40])
                            + (f'\n  ... and {len(missing)-40} more' if len(missing) > 40 else ''))
        if extra:
            findings.append(f'## {loc}: {len(extra)} keys NOT IN SOURCE (dead or renamed)\n'
                            + '\n'.join(f'  - {k}' for k in extra[:20]))

        flagged: list[str] = []
        for k in sorted(set(src) & set(tgt)):
            n_checked += 1
            for sev, msg in check_pair(k, src[k], tgt[k], loc):
                n_flagged += 1
                flagged.append(f'  [{sev}] {k}\n'
                               f'      en: {src[k][:160]}\n'
                               f'      {loc}: {tgt[k][:160]}\n'
                               f'      -> {msg}')
        if flagged:
            findings.append(f'## {loc}: {len(flagged)} mechanical findings\n'
                            + '\n'.join(flagged))

        # Judge batch: highest-consequence pairs this stage could NOT settle.
        ranked = sorted((set(src) & set(tgt)),
                        key=lambda k: (-suspicion(src[k]), k))[:a.limit]
        lines = [f'### {loc} ({len(ranked)} pairs, ranked by consequence)', '']
        for k in ranked:
            lines += [f'KEY: {k}', f'EN:  {src[k]}', f'{loc.upper()}:  {tgt[k]}', '']
        batches.append('\n'.join(lines))

    report = a.out / 'mechanical-findings.md'
    report.write_text(
        '# Mechanical translation findings\n\n'
        f'Source `{a.source}`, {len(src)} keys, locales {a.locales}. '
        f'{n_checked} pairs checked, {n_flagged} flagged.\n\n'
        'These are settled WITHOUT judgement - placeholder parity, digits, unit\n'
        'tokens, untranslated copies, length outliers. Fix these before reading\n'
        'any prose: they are cheap, certain, and they are the class that ships.\n\n'
        + ('\n\n'.join(findings) if findings else '(nothing flagged)\n'),
        encoding='utf-8')

    batch = a.out / 'judge-batch.md'
    batch.write_text('# Pairs for semantic review\n\n'
                     'Ranked by what an error would COST a rider, not by how likely\n'
                     'it is to be wrong. Read every one.\n\n'
                     + '\n'.join(batches), encoding='utf-8')

    print(f'{n_checked} pairs checked, {n_flagged} mechanical findings')
    print(f'  {report}')
    print(f'  {batch}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
