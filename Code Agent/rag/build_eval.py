"""Build the q_demo evaluation file for plot-rule questions, with reference answers from density.py.

Each question is answered by the engine through context_text(), so the reference is exactly what
the model should report. The questions are those of the RAG tests of 18 Dec 2026, the R121 965 case
and one lot per subzone. Run again after any change to the engine.

Run from the repository root:  python3 rag/build_eval.py [output]   (default: Q_demo/eval/density.md)
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import density as d  # noqa: E402

# (tag, question as a user writes it, Parcel arguments it should be read as)
QUESTIONS = [
    ("تعریض", "پلاکی به مساحت 200 مترمربع درپهنه R121 قرار دارد. میزان مورد مسیر 15 مترمربع و عرض گذر 10 متر میباشد. ضابطه ساختمانی پلاک را محاسبه کن ؟",
     dict(zone="R121", deed_area=200, street_width=10, widening_area=15)),
    ("تعریض", "پلاکی به مساحت 320 مترمربع درپهنه R131 قرار دارد. میزان مورد مسیر 22 مترمربع و عرض گذر 12 متر میباشد. ضابطه ساختمانی پلاک را محاسبه کن ؟",
     dict(zone="R131", deed_area=320, street_width=12, widening_area=22)),
    ("تعریض", "مساحت 375 مترمربع پهنه \"R132\" میزان مورد مسیر 22 مترمربع عرض گذر 16 متر ضابطه ?",
     dict(zone="R132", deed_area=375, street_width=16, widening_area=22)),
    ("تعریض", "پلاکی به مساحت 265 مترمربع درپهنه R222 قرار دارد. میزان مورد مسیر 35 مترمربع و عرض گذر 16 متر میباشد. ضابطه ساختمانی پلاک را محاسبه کن ؟",
     dict(zone="R222", deed_area=265, street_width=16, widening_area=35)),
    ("تعریض", "R221، سند 230، مورد مسیر 30، گذر 10",
     dict(zone="R221", deed_area=230, street_width=10, widening_area=30)),
    ("تعریض", "پلاکی در زیرپهنه R221 قرار دارد، مساحت آن ۲۷۵ مترمربع و عرض گذر پیشنهادی ۱۰ متر است. مورد مسیر پلاک نیز ۳۵ مترمربع است. ضابطه؟",
     dict(zone="R221", deed_area=275, street_width=10, widening_area=35)),
    ("تعریض", "پلاکی در زیرپهنه R131 با مساحت سند 300 مترمربع، عرض گذر 12 متر و مورد مسیر 40 مترمربع. ضابطه؟",
     dict(zone="R131", deed_area=300, street_width=12, widening_area=40)),
    ("تعریض", "پلاکی در زیرپهنه R131 با مساحت سند 300 مترمربع، عرض گذر 10 متر و مورد مسیر 150 مترمربع. ضابطه؟",
     dict(zone="R131", deed_area=300, street_width=10, widening_area=150)),
    ("تشویق", "پلاکی در زیرپهنه R121 با مساحت سند 965 مترمربع، عرض گذر 12 متر و مورد مسیر 105 مترمربع. ضابطه؟",
     dict(zone="R121", deed_area=965, street_width=12, widening_area=105)),
    ("تشویق", "پلاکی در زیرپهنه R121 به مساحت 900 مترمربع و عرض گذر 10 متر. پلاک حاصل تجمیع نیست و در محدوده استحفاظی باغات قرار ندارد. ضابطه؟",
     dict(zone="R121", deed_area=900, street_width=10)),
    ("بافت فرسوده", "پلاکی در بافت فرسوده از تجمیع 4 قطعه در زیرپهنه R121 به مساحت 900 مترمربع و عرض گذر 10 متر. ضابطه؟",
     dict(zone="R121", deed_area=900, street_width=10, in_worn_fabric=True, merged_parcels=4)),
    ("3-1-7", "عرض گذر 12 متر، مساحت 400، پهنه R131، با استفاده از بند 3-1-7. ضابطه؟",
     dict(zone="R131", deed_area=400, street_width=12, use_3_1_7=True)),
    ("توقف", "پلاکی در زیرپهنه R121 به مساحت 300 مترمربع و عرض گذر 5 متر. ضابطه؟",
     dict(zone="R121", deed_area=300, street_width=5)),
]

# One lot per subzone that the engine computes: Table 17 threshold area, on its minimum street
for code, z in d.SUBZONES.items():
    if z.status_quo or z.floors is None:
        continue
    area, width = max(z.min_lot or 300, 200), z.min_street or 12
    QUESTIONS.append(("زیرپهنه", f"پلاکی در زیرپهنه {code} به مساحت {area:g} مترمربع و عرض گذر {width:g} متر. ضابطه؟",
                      dict(zone=code, deed_area=area, street_width=width)))


def reference(args: dict) -> str:
    """The parts of context_text() an answer must contain: rules, messages, questions, alternatives."""
    p = d.Parcel(**args)
    text = d.context_text(p, d.compute(p))
    start = text.find("\nضابطه")
    return text[start:].strip() if start >= 0 else text


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "Q_demo" / "eval" / "density.md"
    lines = ["# ضابطه پلاک: پرسش‌های ارزیابی موتور تراکم", "",
             "پاسخ مرجع از density.py (context_text) ساخته شده است. با `python3 rag/build_eval.py` دوباره بسازید.",
             "به‌خاطر دمای 0.6 مدل در حالت فکر کردن، هر پرسش را دست‌کم سه بار بپرسید.", ""]
    for i, (tag, question, args) in enumerate(QUESTIONS, 1):
        lines += [f"## پرسش {i}. [{tag}] {question}", "", f"**پاسخ:** {reference(args)}", "",
                  "**منبع:** density.py (نتیجه محاسبه)", ""]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"{out}: {len(QUESTIONS)} questions")


if __name__ == "__main__":
    main()
