# Suggested code changes: run the density engine inside q_demo

Status: **implemented on 19 Dec 2026, see [Implementation](#implementation-19-dec-2026).** The `DENSITY_ENGINE_PATH` setting below was later replaced by a copy of `density.py` inside q_demo. Open questions answered the same day, see [Decisions](#decisions-19-dec-2026). The code below was prototyped against the real `density.py` and checked on every plot question asked during the RAG tests of 18 Dec 2026 (see [Prototype check](#prototype-check)).

## Why

With RAG alone, the local model (Qwen3-8B) has to carry out an 8 to 9 step calculation from Markdown text. Over seven rounds of fixes it kept dropping a different step each time: the Table 17 area check, the widening rule, FAR on the deed area, the extra floor, the height for the new floor count. See [rag/TUNING_LOG.md](rag/TUNING_LOG.md). Two things in the q_demo code make this worse and cannot be changed from `.env`:

- `THINKING_SAMPLING` uses temperature 0.6, so the same question can get a different answer on each run.
- `THINKING_RULE` tells the model to "Think briefly … Do not check the same thing twice", which encourages it to skip steps.

The engine already gives the right answer (37 tests). So q_demo runs it and hands the result to the model as the first passage. The model only writes it up.

## How a question flows

```
question
  ├─ 1. plot_rules.parse_plot_question(): zone, deed area, street width, widening, options
  │       all three of zone + area + street found?  ── no ──► unchanged: RAG only
  │                     │ yes
  ├─ 2. density.compute() + density.context_text()  ──► Document, role "engine"
  ├─ 3. normal retrieval (zones.md, procedure.md) with MAX_CONTEXT_CHARS minus the engine text
  └─ 4. prompt: [Source 1 | CALCULATION ENGINE …] first, rule 8: "report its numbers as given"
```

`RagChain.invoke` is the one place to change. The CLI (`query.py`), the web UI (`webui/backend.py`) and the JSON API (`webui/api_server.py`) all go through it.

With `DENSITY_ENGINE_PATH` unset, q_demo behaves exactly as it does today.

## Part A: Research repository (`density.py`)

### A1. New function `context_text(parcel, result)`

`report()` is meant for the terminal. It contains internal codes (`TBL-18`, `A6`, `OI-02`) and `m²`. The model needs plain Persian text in the answer structure we agreed on: the remainder label for coverage, a percent next to every coverage area, the top floor on its own line, the approved message texts verbatim, and the applicant questions. It also needs the alternative result for each question, because q_demo has no conversation memory. Every question is answered on its own, and the web UI history is display only.

Add to `density.py`, after `report()`:

```python
_INTERNAL_CODE = re.compile(r"\s*/?\s*\b(?:A\d+|P\d+|OI-\d+)\b")


def _clause(rule: str) -> str:
    """Trace rule id for readers: internal codes dropped, TBL-18 -> جدول 18."""
    rule = _INTERNAL_CODE.sub("", rule).strip(" /")
    rule = re.sub(r"\bTBL-(\d+)\b", r"جدول \1", rule)
    return f"بند {rule}" if rule and rule[0].isdigit() else rule


def _num(v) -> str:
    return "—" if v is None else (f"{v:g}" if isinstance(v, float) else str(v))


def _coverage_label(r: Result) -> str:
    return ("سطح اشغال (بر اساس مساحت باقیمانده)"
            if r.area_coverage_base and r.area_coverage_base < r.area_density_base else "سطح اشغال")


def context_text(p: Parcel, r: Result, alternatives: bool = True) -> str:
    """
    The result as plain Persian text for a language model: the data read from the question,
    the steps with clause numbers only, the rules, messages and applicant questions. With
    `alternatives`, the result for each question's "yes" too, since the model cannot ask back.
    """
    out = ["نتیجه محاسبه موتور ضوابط (density.py) برای پلاک این سؤال. اعداد قطعی است.", "",
           "داده‌های خوانده‌شده از سؤال:",
           f"- زیرپهنه: {p.zone}",
           f"- مساحت سند: {_num(p.deed_area)} مترمربع",
           f"- عرض گذر پیشنهادی: {_num(p.street_width)} متر"]
    if p.widening_area:
        out.append(f"- مورد مسیر: {_num(p.widening_area)} مترمربع")
    if p.in_worn_fabric:
        out.append(f"- بافت فرسوده، تجمیع {p.merged_parcels} قطعه")
    elif p.merged_parcels > 1:
        out.append(f"- حاصل تجمیع {p.merged_parcels} قطعه (خارج از بافت فرسوده)")
    if not p.has_basement:
        out.append("- بدون زیرزمین")
    if p.use_3_1_7:
        out.append("- با استفاده از بند 3-1-7")
    if p.reduce_coverage_for_units:
        out.append("- با کاهش سطح اشغال برای واحد بیشتر")

    if r.status != "ok" or r.far_pct is None:
        out += ["", "ضابطه: محاسبه نمی‌شود."]
        if r.messages:
            out += ["", "پیام:"] + [f"- {m}" for m in r.messages]
        return "\n".join(out)

    out += ["", "مراحل محاسبه:"]
    out += [f"{i}. [{_clause(rule)}] {text}" for i, (rule, text) in enumerate(r.trace, 1)]
    out += ["", "ضابطه:",
            f"- تراکم: {_num(r.far_pct)}٪ = {_num(r.far_area)} مترمربع",
            f"- {_coverage_label(r)}: {_num(r.coverage_pct)}٪ = {_num(r.coverage_area)} مترمربع",
            f"- تعداد طبقات: {r.floors}"]
    if r.top_floor_area is not None:
        out.append(f"- زیربنای طبقه آخر: {r.top_floor_pct:.1f}٪ = {_num(r.top_floor_area)} مترمربع")
    out += [f"- حداکثر ارتفاع: {r.max_height:.2f} متر، به‌اضافه 0.8 تا 1 متر جان‌پناه",
            f"- سطح اشغال زیرزمین: {_num(r.basement_coverage_pct)}٪ = {_num(r.basement_coverage_area)} مترمربع",
            f"- فضای باز: {_num(r.open_area)} مترمربع (هر واحد {_num(r.open_per_unit)} مترمربع)",
            f"- حداکثر تعداد واحد: {r.max_units}"]
    if r.far_area_realizable is not None and r.far_area_realizable < r.far_area:
        out.append(f"- زیربنای قابل تحقق: {_num(r.far_area_realizable)} مترمربع")
    if r.messages:
        out += ["", "پیام:"] + [f"- {m}" for m in r.messages]

    asks = []  # (question, Parcel field that a "yes" turns on, heading of the alternative)
    if r.floors_if_coverage_reduced and not p.use_3_1_7:
        asks.append((QUESTION_3_1_7, "use_3_1_7", "اگر متقاضی از بند 3-1-7 استفاده کند"))
    if r.units_offer and not p.reduce_coverage_for_units:
        asks.append((QUESTION_REDUCE_COVERAGE, "reduce_coverage_for_units", "اگر متقاضی سطح اشغال را کم کند"))
    if asks:
        out += ["", "پرسش از متقاضی:"] + [f"- {q}" for q, _, _ in asks]
    if alternatives:
        for _, field_name, heading in asks:
            a = compute(dataclasses.replace(p, **{field_name: True}))
            out += ["", f"{heading}: تراکم {_num(a.far_pct)}٪ = {_num(a.far_area)}، {_coverage_label(a)} "
                        f"{_num(a.coverage_pct)}٪ = {_num(a.coverage_area)}، {a.floors} طبقه، ارتفاع "
                        f"{a.max_height:.2f} متر، {a.max_units} واحد."]
    return "\n".join(out)
```

It needs `import dataclasses` and `import re` at the top of `density.py` (today it imports neither; `from dataclasses import dataclass, field` is there).

`compute()` and the calculation itself do not change.

### A2. Tests in `test_density.py`

- `context_text_has_no_internal_codes`: for every zone and a few lots, the text contains none of `TBL-`, `A3` to `A6`, `P1` to `P8`, `OI-`, `m²`.
- `context_text_labels`: R221 230/10/30 contains «سطح اشغال (بر اساس مساحت باقیمانده): 55٪ = 110 مترمربع», «زیربنای طبقه آخر: 19.0٪ = 38 مترمربع», the duplex message and «در صورت تامین پارکینگ، آیا سطح اشغال کمتر گردد؟».
- `context_text_alternative_3_1_7`: R131 300/12/40 contains «اگر متقاضی از بند 3-1-7 استفاده کند: … 6 طبقه، ارتفاع 23.80 متر».
- `context_text_stop`: R121 300 with a 5 m street gives «ضابطه: محاسبه نمی‌شود.» and the street message.

## Part B: q_demo

### B1. `src/q_demo/config.py`: two settings

```python
# Plot-rule questions ("ضابطه" of a lot) are answered from the density engine's result when the
# question names a zone, the deed area and the street width. Path to density.py; empty = off,
# and q_demo works as before.
DENSITY_ENGINE_PATH = os.getenv("DENSITY_ENGINE_PATH", "").strip()
```

`.env`: `DENSITY_ENGINE_PATH=/home/<user>/repos/Research/Code Agent/density.py`

### B2. New module `src/q_demo/plot_rules.py`

```python
"""
Plot-rule questions: read the lot from the question, run the density engine, and return its result
as the first passage. Anything missing or failing returns None, and the question is answered by
retrieval alone as before.
"""

from __future__ import annotations

import importlib.util
import logging
import re
import sys
from pathlib import Path

from langchain_core.documents import Document

from .config import DENSITY_ENGINE_PATH
from .text_utils import normalize_text

logger = logging.getLogger(__name__)

_NUM = r"(\d+(?:\.\d+)?)"
_ZONE = re.compile(r"\b(R1-121|R\s?\d{3})\b", re.IGNORECASE)
# Up to 25 characters of words between the keyword and its number ("مساحت سند آن 300").
# Widening is read first and blanked out, so "مساحت مورد مسیر 22" is never taken as the deed area.
_FIELDS = (
    ("widening_area", re.compile(rf"(?:مورد\s*مسیر|تعریض|عقب\s*‌?نشینی)[^\d\n]{{0,25}}{_NUM}")),
    ("street_width", re.compile(rf"(?:گذر|معبر)[^\d\n]{{0,25}}{_NUM}")),
    ("deed_area", re.compile(rf"(?:مساحت|سند)[^\d\n]{{0,25}}{_NUM}")),
)
_PIECES = re.compile(rf"{_NUM}\s*(?:قطعه|پلاک)")
_NOT_MERGED = re.compile(r"تجمیع\s*نیست|تجمیعی\s*نیست")
_NOT_GARDEN = re.compile(r"باغات\s*(?:قرار\s*)?ندارد|باغات\s*نیست")

_engine = None


def load_engine():
    """density.py from DENSITY_ENGINE_PATH, imported once; None when unset or broken."""
    global _engine
    if _engine is not None or not DENSITY_ENGINE_PATH:
        return _engine
    path = Path(DENSITY_ENGINE_PATH).expanduser()
    try:
        spec = importlib.util.spec_from_file_location("density", path)
        module = importlib.util.module_from_spec(spec)
        sys.modules["density"] = module  # its dataclasses look the module up by name
        spec.loader.exec_module(module)
        _engine = module
    except Exception as e:
        logger.warning("Density engine %s not loaded: %s", path, e)
    return _engine


def parse_plot_question(question: str, known_zones) -> dict | None:
    """Parcel arguments read from the question, or None unless zone, area and street are all there."""
    text = normalize_text(question)  # Persian digits -> ASCII, as at ingest
    m = _ZONE.search(text)
    if not m:
        return None
    zone = m.group(1).upper().replace(" ", "")
    if zone not in known_zones:
        return None
    rest = text.replace(m.group(0), " ")
    found = {}
    for key, pattern in _FIELDS:
        mm = pattern.search(rest)
        if mm:
            found[key] = float(mm.group(1))
            rest = rest[:mm.start()] + " " * (mm.end() - mm.start()) + rest[mm.end():]
    if "deed_area" not in found or "street_width" not in found:
        return None
    args = {"zone": zone, **found}
    pieces = _PIECES.search(text)
    if re.search(r"بافت\s*فرسوده", text):
        args["in_worn_fabric"] = True
        args["merged_parcels"] = int(float(pieces.group(1))) if pieces else 2
    elif "تجمیع" in text and not _NOT_MERGED.search(text):
        args["merged_parcels"] = int(float(pieces.group(1))) if pieces else 2
    if "باغات" in text and not _NOT_GARDEN.search(text):
        args["in_garden_protection"] = True
    if re.search(r"بدون\s*زیرزمین", text):
        args["has_basement"] = False
    if "3-1-7" in text and re.search(r"\bبا\b|استفاده", text):
        args["use_3_1_7"] = True
    if re.search(r"کاهش\s*سطح\s*اشغال", text):
        args["reduce_coverage_for_units"] = True
    return args


def engine_passage(question: str) -> tuple[Document | None, dict | None]:
    """(passage, parsed arguments); (None, None) when the engine is off or does not apply."""
    engine = load_engine()
    if engine is None:
        return None, None
    args = parse_plot_question(question, engine.SUBZONES)
    if args is None:
        return None, None
    try:
        parcel = engine.Parcel(**args)
        text = engine.context_text(parcel, engine.compute(parcel))
    except Exception as e:
        logger.warning("Density engine failed for %s: %s", args, e)
        return None, args
    meta = {"source": "density.py", "section": "نتیجه محاسبه", "doc_role": "engine",
            "source_type": "engine", "lang": "fa"}
    return Document(page_content=text, metadata=meta), args
```

### B3. `src/q_demo/query.py`

**System prompt.** Name the third kind of passage and add rule 8:

```diff
 The context has two kinds of passages:
+- A CALCULATION ENGINE passage, when present, is the computed result of the rules for the lot in the question. Its numbers are final.
 - PRIMARY DOCUMENT passages come from the source documents (PDF files). …
 …
 6. If the context does not contain the answer, say so plainly. Do not guess and do not use outside knowledge.
+8. When there is a CALCULATION ENGINE passage, report its data, rules, messages and questions as given, in that order. Do not recompute, round or change its numbers, and do not replace them with numbers from other passages. Use the other passages only to explain the clauses it names.
```

The rule is numbered 8 because `THINKING_RULE` is 7 and is added only while the model thinks. Change "two kinds" to "the following kinds".

**`format_docs`.** Give the engine its own label:

```diff
-        role = "READING GUIDE" if is_guide(doc) else "PRIMARY DOCUMENT"
+        role = ("CALCULATION ENGINE" if doc.metadata.get("doc_role") == "engine"
+                else "READING GUIDE" if is_guide(doc) else "PRIMARY DOCUMENT")
```

**`RagChain.invoke`.** Put the engine passage first and give retrieval what is left of the budget:

```diff
+from .plot_rules import engine_passage
 …
         pre_context = read_pre_context() if use_pre_context else ""
-        docs = select_context(self.retriever.invoke(question))
+        engine, plot = engine_passage(question)
+        budget = MAX_CONTEXT_CHARS - (len(engine.page_content) if engine else 0)
+        docs = select_context(self.retriever.invoke(question), max(budget, 0))
+        if engine:
+            docs = [engine] + docs
         retrieved = time.perf_counter()
         stats = {
             "retrieve_s": retrieved - started,
             "pre_context": use_pre_context,
             "pre_context_chars": len(pre_context.strip()),
+            "engine": engine is not None,
+            "plot": plot,
         }
```

`select_context` already takes `max_chars`, and `fit_context` always keeps the best passage, so this needs no other change. The engine text is 300 to 1800 characters, so about 22000 characters are left for retrieval with `MAX_CONTEXT_CHARS=24000`.

**`ask()` (CLI source list) and `format_stats()`:**

```diff
-            kind = "guide: " if is_guide(d) else ""
+            kind = ("engine: " if d.metadata.get("doc_role") == "engine"
+                    else "guide: " if is_guide(d) else "")
```

```diff
     parts = [f"retrieve {stats['retrieve_s']:.1f}s"]
+    if stats.get("engine"):
+        parts.append("density engine")
```

### B4. Web UI and API

No change is required. The engine passage reaches them through `RagChain.invoke` and is listed under the sources as `density.py (نتیجه محاسبه)`. Optional: in `webui/backend.py` (around line 257), pass `engine=d.metadata.get("doc_role") == "engine"` next to `guide=is_guide(d)` so the sources panel can mark it.

### B5. Tests: `src/tests/test_plot_rules.py` (no Ollama, same style as `test_pre_context.py`)

- **Parsing:** every question in the [prototype table](#prototype-check) gives the arguments shown there, including Persian digits, a zone in quotes and a question over several lines. Questions without the area or the street, or with an unknown zone, give `None`.
- **Chain:** with a fake engine module, the first passage in the prompt is `[Source 1 | CALCULATION ENGINE: density.py, section نتیجه محاسبه]`, and the retrieved passages fit `MAX_CONTEXT_CHARS` minus its length.
- **Off:** with `DENSITY_ENGINE_PATH=""`, the prompt is identical to today's.
- **Failure:** an engine that raises gives today's prompt and a logged warning, not an error.

### B6. q_demo documents

- `docs/Q_demo_User_Manual.md` (and `_fa`): a section "Plot-rule questions and the density engine". It covers what the question must contain, how to see that the engine was used (`density engine` in the timing line, `engine:` in the sources), and how to turn it off.
- Settings table and `.env.example`: `DENSITY_ENGINE_PATH`.
- `docs/Q_demo_Technical_Reference.md` and `docs/Q_demo_Query_Walkthrough.md`: `plot_rules.py`, the third passage kind, and rule 8.

## Part C: RAG files and evaluation

- **`data/pre-context.txt`** (new): the answer structure, read on every question.

  > پاسخ را با بخش‌های «داده‌ها»، «مراحل محاسبه»، «ضابطه»، «پیام» و «پرسش از متقاضی» بنویسید. اگر منبع «نتیجه محاسبه» هست، اعداد، برچسب‌ها و متن پیام‌ها و پرسش‌های آن را عیناً بنویسید و حالت جایگزین را بعد از پرسش بیاورید.

- **`rag/zones.md`**: once the engine is in use and the evaluation passes, shorten the widening steps and the worked examples. They were added only to make up for the model's arithmetic. Smaller sections are retrieved more precisely and leave room for explanation passages.
- **`eval/density.md`** (new, q_demo Evaluation tab format, «پرسش N.» / «پاسخ:»): the test questions of 18 Dec plus one per zone, with reference answers generated from `context_text`. Each change of settings can then be marked and compared in `eval/results/*.csv`. Because of temperature 0.6, ask each question at least three times.

## Rollout

1. Part A in Research (tests pass), commit.
2. Part B in the q_demo repository on a branch, tests pass with `uv run pytest`.
3. Set `DENSITY_ENGINE_PATH`, add `data/pre-context.txt`, and run the evaluation file three times. Compare with the RAG-only runs (`DENSITY_ENGINE_PATH=` empty).
4. Then shorten `zones.md` (Part C) and evaluate again.

## Risks

| Risk | Mitigation |
|---|---|
| A number is read into the wrong field | Only a number within 25 characters after its keyword is taken, and widening is read first. The data read appear first in the passage and in «داده‌ها», so the expert sees them. |
| The model still "corrects" the engine's numbers | Rule 8 and the CALCULATION ENGINE label. The evaluation compares the answer's numbers with Source 1. |
| The engine path is wrong or the engine raises | A warning in the log, and the answer comes from retrieval as today. |
| The PDF of the plan is indexed and contradicts the engine | The engine passage is first and rule 8 puts it above the others. No PDF is indexed today (decision 2). If one is added later, keep the plan PDF out of the index. |
| A question names two zones or two lots | The first zone is used and the data read are shown. Questions about several lots are out of scope. |

## Prototype check

`parse_plot_question` and `context_text` were run as prototypes against `density.py` (not committed):

| Question (shortened) | Arguments read |
|---|---|
| پلاکی به مساحت 200 … R121 … مورد مسیر 15 … عرض گذر 10 | R121, area 200, street 10, widening 15 |
| … مساحت 320 … "R131" … مورد مسیر 22 … عرض گذر 12 | R131, 320, 12, 22 |
| مساحت 375 / پهنه "R132" / مورد مسیر 22 / عرض گذر 16 (several lines) | R132, 375, 16, 22 |
| R221، سند 230، مورد مسیر 30، گذر 10 | R221, 230, 10, 30 |
| … R221 … مساحت آن ۲۷۵ … عرض گذر پیشنهادی ۱۰ … مورد مسیر ۳۵ (Persian digits) | R221, 275, 10, 35 |
| … R121 … 900 … پلاک حاصل تجمیع نیست و در محدوده استحفاظی باغات قرار ندارد | R121, 900, 10; not merged, not garden |
| بافت فرسوده از تجمیع 4 قطعه … R121 … 900 … گذر 10 | R121, 900, 10; worn fabric, 4 parcels |
| عرض گذر 12 متر، مساحت 300، پهنه R131، با استفاده از بند 3-1-7 | R131, 300, 12; 3-1-7 on |
| ارتفاع مجاز R131 چقدر است؟ / پهنه R131 گذر 12 / R999 … | none: RAG only |

For R221 230/10/30, `context_text` gives FAR 160٪ = 368, «سطح اشغال (بر اساس مساحت باقیمانده): 55٪ = 110», 4 floors, top floor 19.0٪ = 38, 17.40 m, basement 130, 3 units, the duplex and parking messages, and the alternative with reduced coverage (50٪ = 100, 4 units). This is the answer the local model failed to produce in four rounds. For R131 300/12/40, the 3-1-7 alternative is 6 floors and 23.80 m. With a 5 m street, the text is «ضابطه: محاسبه نمی‌شود.» plus the street message.

## Decisions (19 Dec 2026)

The open questions were answered:

1. **Where the q_demo changes go:** only in the local copy `Code Agent/Q_demo/`. They stay local and are not pushed (the folder is in `Code Agent/.gitignore`). No patch file is needed.
2. **PDF in `data/pdf_files`:** none now. `ingest --reset` has been run, and only the Markdown files are indexed. A PDF may be added later, so rule 8 and the CALCULATION ENGINE label stay as the safeguard (see Risks).
3. **System prompt:** add the CALCULATION ENGINE passage kind and rule 8 only. `THINKING_RULE` stays unchanged.
4. **Engine fixes (R131, deed 300, widening 150):** all three are approved:
   - top-floor wording: when the remainder is more than one floor, say the top floor is a full floor
   - drop «از میان 20 مترمربع» when the candidates are equal
   - ask 3-1-7 only when it actually lowers the coverage

   The user also asked for the message «جهت اطمینان از صحت این پاسخ به مراجعه کارشناس توصیه می‌شود.» It is shown (a) on every answer that ends with a question to the applicant (3-1-7 or lower coverage), and (b) always when one of the three fixes applies.

   **Applied on 19 Dec 2026** in `density.py` as `MSG_EXPERT_CHECK`, the last item of `Result.messages`, with three new tests (40 in total). Because it is a message, `context_text` passes it to the model under «پیام» with no extra code. `ALGORITHM.md`, `rag/procedure.md` and `REVISIONS.md` (item 12) were updated.

5. **Stopgap "step 0" in `rag/zones.md`:** kept as a suggestion for later, not applied. See [Future suggestions](#future-suggestions).

Paths after the restructure: the engine is `Code Agent/density.py`, so `DENSITY_ENGINE_PATH=/home/<user>/repos/Research/Code Agent/density.py`.

## Implementation (19 Dec 2026)

**Research (committed):**
- `density.py`: `context_text()` (section 6), with two changes to the draft above: an inference code is named in words in the step's clause (A6 → «فضای باز در موارد مسکوت»), and the widening share is printed with `٪`. A stopped plot also lists its steps.
- `test_density.py`: the A2 tests and a check that the q_demo copy matches, 46 tests in total.
- `rag/build_eval.py`: writes `Q_demo/eval/density.md` (27 questions: those of 18 Dec, R121 965/12/105, and one lot per subzone), with reference answers from `context_text`.

**`Code Agent/Q_demo/` (local only, not in git):**
- `src/q_demo/density.py`: a copy of the engine, so it is always on. At first the engine was loaded from a path in the `DENSITY_ENGINE_PATH` setting (B1). On the user's request, that setting was removed and the file was copied into the package. After any change to `density.py` here, copy it again: `cp density.py Q_demo/src/q_demo/`. `test_q_demo_copy_is_current` in `test_density.py` fails until you do.
- `src/q_demo/plot_rules.py`: as in B2, plus a zone pattern that also works when the code touches Persian letters, refusals of 3-1-7 looked for only near the clause number, a check that the engine has the functions it needs, and a warning logged once per bad path.
- `src/q_demo/query.py`: the CALCULATION ENGINE kind, rule 8, `is_engine()`, the engine passage first with the rest of the budget for retrieval, `engine`/`plot` in the stats, `density engine` in the timing line, `engine:` in the sources. While thinking, rule 7 now goes between rules 6 and 8.
- `src/tests/test_plot_rules.py`: 21 tests (parsing, prompt, budget, no engine, failures, rule order, and the real engine).
- Docs: User Manual (setting and the section "Plot-rule questions and the density engine"), Technical Reference (settings, prompt, `plot_rules.py`, tests), Query Walkthrough (step 9a).
- `data/pre-context.txt` and `eval/density.md`.

**Not run here:** this machine has no pip or venv, so q_demo's dependencies could not be installed. The new tests, `test_pre_context.py` and the thinking-rule test were run against stand-ins for pytest and langchain. Run `uv run pytest` in the real environment.

**Known gap:** `compute()` fails for R255 (no floor limit). q_demo catches it and answers that question from retrieval alone.

## Future suggestions

- **Step 0 in `rag/zones.md` for R111 to R132** (RAG only, until the engine is connected). On R121, deed 965, street 12, widening 105, the model skipped the large-lot incentive (2-11-12): the clause sits in the second part of each zone chunk, and the steps in the first part never point to it. Proposed text: «0. پیش از هر چیز: اگر مساحت سند ≥ 3 برابر حداقل تفکیک، پلاک تجمیعی نیست و در محدوده باغات نیست، و گذر ≥ 10 است ← ضابطه زیرپهنه بالاتر (بخش «تشویق‌ها»)؛ همه گام‌های بعد با اعداد آن.» Step 9 (duplex) would also get an explicit example: «فقط اگر تعداد واحد کمتر از تعداد طبقات است، مثلاً 3 واحد و 4 طبقه.» `zones.md` is generated, so the change belongs in `rag/build_zones.py`.
