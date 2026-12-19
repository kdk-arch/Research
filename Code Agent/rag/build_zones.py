"""Build rag/zones.md: one self-contained RAG chunk per subzone, every number taken from density.py.

The local model cannot call the engine and is weak at multi-step derivation, so each chunk states
the base rules, every Table 18 row with its height and open space already derived (A4, A6), the
narrow-street fallback (A3), the large-lot incentive targets and the 3-1-7 result.

Run from the repository root:  python3 rag/build_zones.py
"""
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import density as d  # noqa: E402

NAMES = {
    "R111": "مسکونی دو طبقه (مسکونی با تراکم کم)",
    "R121": "مسکونی سه طبقه (مسکونی با تراکم متوسط)",
    "R122": "مسکونی چهار طبقه (مسکونی با تراکم متوسط)",
    "R131": "مسکونی پنج طبقه (مسکونی با تراکم زیاد)",
    "R132": "مسکونی شش طبقه (مسکونی با تراکم زیاد)",
    "R211": "مسکونی ویژه بافت تاریخی",
    "R221": "مسکونی ویژه بافت مرکزی چهار طبقه",
    "R222": "مسکونی ویژه بافت مرکزی پنج طبقه",
    "R231": "مسکونی ویژه بافت ارزشمند روستایی",
    "R241": "مسکونی ویژه بلندمرتبه، هفت تا نه طبقه",
    "R242": "مسکونی ویژه بلندمرتبه، ده تا دوازده طبقه",
    "R251": "مجتمع مسکونی با تراکم کم",
    "R252": "مجتمع مسکونی با تراکم متوسط",
    "R253": "مجتمع مسکونی با تراکم زیاد",
    "R254": "مجتمع مسکونی با تراکم بسیار زیاد",
    "R255": "مجتمع مسکونی با تراکم بسیار زیاد با ارتفاع نامحدود",
    "R1-121": "پهنه اندیس‌دار منطقه 1 (جدول 19)",
}
GROUP = {"R1": "مسکونی عام (R1)", "R2": "مسکونی ویژه (R2)", "R2C": "مسکونی ویژه (R2)، مجتمع‌های مسکونی",
         "R1X": "پهنه اندیس‌دار (جدول 19)"}


def g(x):
    return f"{x:g}"


def height(z, floors):
    """Height for a floor count in this zone: the zone's own approved value at its own floors (A4)."""
    if z.floors == floors and z.max_height:
        return z.max_height
    return d.height_for_floors(floors)[0]


def open_space(z, floors):
    """Open space per unit: the zone's own value, or the smaller one where the plan is silent (A6)."""
    if z.floors == floors or z.open_per_unit is None:
        return z.open_per_unit if z.open_per_unit is not None else d.OPEN_BY_FLOORS.get(floors)
    return min(v for v in (z.open_per_unit, d.OPEN_BY_FLOORS.get(floors)) if v is not None)


def chunk(z):
    code = z.code
    out = [f"## زیرپهنه {code}: {NAMES[code]} — ضابطه پایه و جدول 18", "", hook(code, "تراکم، سطح اشغال، تعداد "
           "طبقات، ارتفاع، زیرزمین و فضای باز"), "", f"زیرپهنه {code} در گروه {GROUP[z.family]} است."]
    if z.status_quo:
        out += ["", f"ضابطه {code}: «{z.notes[0]}». برای {code} عدد تراکم، تعداد طبقات و سطح اشغال تعیین "
                     "نمی‌شود و محاسبه انجام نمی‌شود."]
        return out

    # Base rule (Table 17)
    cond = [f"مساحت سند حداقل {g(z.min_lot)} مترمربع"]
    if z.min_street is not None:
        cond.append(f"عرض گذر پیشنهادی حداقل {g(z.min_street)} متر")
    floors = f"{z.floors} طبقه" if z.floors else "ارتفاع نامحدود (نشانه شهری)"
    h = f"{z.max_height:.2f} متر" if z.max_height else "نامحدود"
    table = "جدول 19" if z.family == "R1X" else "جدول 17"
    out += ["", f"ضابطه پایه {code} ({table})، به شرط " + " و ".join(cond) + ":",
            f"- تراکم: {g(z.far)}٪ مساحت سند",
            f"- تعداد طبقات: {floors}",
            f"- سطح اشغال: {g(z.coverage)}٪",
            f"- حداکثر ارتفاع: {h} (بدون زیرزمین 1.5 متر کمتر؛ به‌اضافه 0.8 تا 1 متر جان‌پناه)"
            + (f"؛ با طبقه اضافه تعریض ({z.floors + 1} طبقه): {height(z, z.floors + 1):.2f} متر"
               if z.floors and z.max_height else ""),
            f"- سطح اشغال زیرزمین: {g(z.coverage + 10)}٪ (سطح اشغال + 10)"]
    if z.open_per_unit is not None:
        out.append(f"- حداقل فضای باز هر واحد: {g(z.open_per_unit)} مترمربع")
    out.append(f"- حداقل مساحت تفکیک: {g(z.min_subdivision)} مترمربع")
    if z.min_street is None:
        out.append(f"- حداقل عرض معبر: در جدول برای {code} تعیین نشده است")
    for note in z.notes:
        if not note.startswith(("OI-02", "ردیف R255")):
            out.append(f"- توضیح: {note}")

    # Below the base thresholds
    if code in d.TABLE_18:
        out += ["", f"اگر مساحت سند کمتر از {g(z.min_lot)} مترمربع یا عرض گذر کمتر از {g(z.min_street)} متر باشد، "
                     f"ضابطه از جدول 18 گرفته می‌شود. از ردیف‌های زیر، ردیفی که مساحت سند در آن است و عرض گذرش "
                     f"کافی است انتخاب می‌شود؛ اگر گذر برای ردیف مساحت کافی نیست، ردیف پایین‌تری که گذرش کافی است:"]
        for lo, hi, far, st, fl, cov in d.TABLE_18[code]:
            rng = f"{g(lo)} مترمربع و بیشتر" if hi == math.inf else f"{g(lo)} تا کمتر از {g(hi)} مترمربع"
            out.append(f"- مساحت {rng}، گذر حداقل {g(st)} متر: تراکم {g(far)}٪، {fl} طبقه، سطح اشغال {g(cov)}٪، "
                       f"ارتفاع {height(z, fl):.2f} متر، فضای باز هر واحد {g(open_space(z, fl))} مترمربع "
                       f"(با طبقه اضافه تعریض: {fl + 1} طبقه، ارتفاع {height(z, fl + 1):.2f} متر)")
    elif z.family != "R1X" and z.min_lot is not None:
        out += ["", f"{code} در جدول 18 ردیفی ندارد. اگر مساحت سند کمتر از {g(z.min_lot)} مترمربع باشد، "
                     "ضابطه‌ای وجود ندارد."]
        if z.min_street is not None and z.floors and z.min_street > min(w for w, _ in d.TABLE_16):
            out.append(f"اگر فقط عرض گذر کمتر از {g(z.min_street)} متر باشد، تعداد طبقات از جدول 16 و تراکم برابر "
                       "«طبقات × سطح اشغال» است (حداکثر تراکم پایه):")
            for w, fl16 in sorted(d.TABLE_16):
                if w >= z.min_street:
                    continue
                fl = min(z.floors, fl16)
                far = min(z.far, fl * z.coverage)
                out.append(f"- گذر {g(w)} تا کمتر از {g(next((x for x, _ in sorted(d.TABLE_16) if x > w), z.min_street))} "
                           f"متر: {fl} طبقه، تراکم {g(far)}٪، سطح اشغال {g(z.coverage)}٪، "
                           f"ارتفاع {height(z, fl):.2f} متر، فضای باز هر واحد {g(open_space(z, fl))} مترمربع")

    out += example(z)
    out += widening_note(code)

    # Second chunk: incentives, 3-1-7 and height notes; dropped if the zone has none
    split = len(out)
    out += ["", "---", "", f"## زیرپهنه {code}: {NAMES[code]} — تشویق‌ها، بند 3-1-7 و ارتفاع", "",
            hook(code, "تشویق قطعه بزرگ، بند 3-1-7 (طبقه اضافه با کاهش سطح اشغال) و ارتفاع")]
    head = len(out)

    # Large-lot incentive (2-11-12), R1 only
    if code in d.R1_LADDER:
        i = d.R1_LADDER.index(code)
        three, five = 3 * z.min_subdivision, 5 * z.min_subdivision
        out += ["", f"تشویق قطعه بزرگ (بند 2-11-12) برای {code}: فقط برای پلاکی که از تجمیع به دست نیامده و در "
                     "محدوده استحفاظی باغات نیست."]
        if i < len(d.R1_LADDER) - 1:
            up1 = d.SUBZONES[d.R1_LADDER[i + 1]]
            out.append(f"- مساحت سند {g(three)} مترمربع یا بیشتر (3 برابر حداقل تفکیک): ضابطه {up1.code} — تراکم "
                       f"{g(up1.far)}٪، {up1.floors} طبقه، سطح اشغال {g(up1.coverage)}٪، ارتفاع {up1.max_height:.2f} متر، "
                       f"فضای باز هر واحد {g(up1.open_per_unit)} مترمربع؛ به شرط گذر حداقل {g(up1.min_street)} متر.")
            if i + 2 < len(d.R1_LADDER):
                up2 = d.SUBZONES[d.R1_LADDER[i + 2]]
                out.append(f"- مساحت سند {g(five)} مترمربع یا بیشتر (5 برابر): ضابطه {up2.code} — تراکم {g(up2.far)}٪، "
                           f"{up2.floors} طبقه، سطح اشغال {g(up2.coverage)}٪، ارتفاع {up2.max_height:.2f} متر؛ به شرط گذر "
                           f"حداقل {g(up2.min_street)} متر. اگر گذر کافی نیست، فقط {up1.code}.")
            else:
                top = d.SUBZONES[d.R1_LADDER[-1]]
                out.append(f"- مساحت سند {g(five)} مترمربع یا بیشتر (5 برابر): فقط تا {top.code} (رده آخر)؛ طبقه تشویقی "
                           "تعلق نمی‌گیرد.")
        else:
            out += [f"- {code} رده آخر است. مساحت سند {g(three)} مترمربع یا بیشتر: 1 طبقه تشویقی، {z.floors + 1} طبقه، "
                    f"تراکم {g(z.far + z.coverage)}٪، ارتفاع {height(z, z.floors + 1):.2f} متر.",
                    f"- مساحت سند {g(five)} مترمربع یا بیشتر: 2 طبقه تشویقی، {z.floors + 2} طبقه، تراکم "
                    f"{g(z.far + 2 * z.coverage)}٪، ارتفاع {height(z, z.floors + 2):.2f} متر."]
        out += ["", f"بند 3-1-7 برای {code}: با کاهش سطح اشغال، یک طبقه بیشتر ({z.floors + 1} طبقه، ارتفاع "
                     f"{height(z, z.floors + 1):.2f} متر) با همان سقف تراکم؛ سطح اشغال جدید = زیربنای تراکم ÷ "
                     f"{z.floors + 1}."]
    elif z.family in ("R2", "R2C"):
        out += ["", f"برای {code} تشویق قطعه بزرگ (2-11-12) و بند 3-1-7 اعمال نمی‌شود؛ این دو فقط برای R1 هستند."]
        if z.family == "R2C":
            out.append(f"برای {code} ارائه طرح توجیهی الزامی است و ساختمان ناپیوسته است.")
    if code in ("R131", "R222", "R251", "R252", "R253"):
        right = d.height_for_floors(z.floors)[0]
        out += ["", f"ارتفاع {z.max_height:.2f} متر {code} مصوب است و برای خود {code} با {z.floors} طبقه عیناً اعلام "
                     f"می‌شود، ولی با قاعده «هر طبقه 3.2 متر» نمی‌خواند ({right:.2f}). برای پهنه‌های دیگر با "
                     f"{z.floors} طبقه، {right:.2f} متر به کار می‌رود."]
    return out if len(out) > head else out[:split]


def hook(code, what):
    """Retrieval hook: the wording users type ("پهنه R131"), so the question embeds close to this chunk."""
    return (f"این بخش برای هر پرسش «ضابطه ساختمانی پلاکی در پهنه {code}» (زیرپهنه {code}) لازم است: "
            f"{what} پلاک‌های {code} از اینجا گرفته می‌شود، نه از مثال‌های زیرپهنه‌های دیگر.")


def widening_note(code):
    """Steps 2, 5 and 6 travel with every zone: the model skipped them when only the zone chunk was retrieved."""
    return ["", f"اگر پلاک {code} مورد مسیر (تعریض) دارد (بند 2-9-24)، به این ترتیب:",
            "1. سهم تعریض = مورد مسیر ÷ مساحت سند. 10٪ یا کمتر: همه چیز بر اساس مساحت سند و طبقه اضافه ندارد؛ "
            "بقیه این فهرست فقط برای بیش از 10٪ است.",
            "2. باقیمانده = سند − مورد مسیر. ردیف جدول با مساحت سند انتخاب می‌شود.",
            "3. زیربنای تراکم = درصد تراکم × مساحت سند، نه باقیمانده. تراکم هرگز بر اساس باقیمانده حساب نمی‌شود.",
            "4. «سطح اشغال (بر اساس مساحت باقیمانده)» = درصد سطح اشغال × باقیمانده. فقط سطح اشغال، زیرزمین و "
            "فضای باز بر اساس باقیمانده‌اند.",
            "5. مقایسه: طبقات ردیف × سطح اشغال گام 4، با زیربنای تراکم گام 3. چون سطح اشغال کوچک شده ولی تراکم نه، "
            "معمولاً کمتر است؛ در این صورت یک طبقه اضافه، و ارتفاع هم ارتفاع تعداد طبقات جدید است (عدد «با طبقه "
            "اضافه تعریض» در بالا). اگر با طبقه اضافه هم نرسید، پیام: «ضابطه پلاک بر اساس مساحت پس از عقب‌نشینی "
            "محاسبه می‌گردد و برای جبران خسارت به واحد املاک مراجعه گردد.»",
            "6. زیربنای طبقه آخر = زیربنای تراکم − (طبقات − 1) × سطح اشغال؛ در «ضابطه» سطر جداگانه دارد، با درصد از "
            "باقیمانده.",
            "7. زیرزمین = (درصد سطح اشغال + 10)٪ × باقیمانده، نه سند.",
            "8. فضای باز = باقیمانده − سطح اشغال؛ تعداد واحد = فضای باز ÷ فضای باز هر واحد، گرد به پایین.",
            "9. اگر تعداد واحد یکی کمتر از طبقات است، در «پیام» عیناً: «با توجه به اینکه تعداد واحد مجاز از تعداد "
            "طبقه مجاز کمتر است پیشنهاد می‌گردد دو طبقه آخر بصورت دوبلکس طراحی گردد.» (دو تا کمتر: «چهار طبقه آخر "
            "بصورت دو واحد دوبلکس»). سپس: n = تعداد طبقات، سطح اشغال پیشنهادی = باقیمانده − n × فضای باز هر واحد؛ "
            "پیام «در صورت تامین پارکینگ (n واحد پارکینگ): با کاهش سطح اشغال به … مترمربع (…٪)، سرانه فضای باز "
            "برای n واحد تامین می‌گردد» و پرسش «در صورت تامین پارکینگ، آیا سطح اشغال کمتر گردد؟»"]


def example(z):
    """One worked lot from the engine: the Table 18 row just below the Table 17 threshold, with widening over 10%,
    so the model sees every widening step done with this zone's own numbers."""
    if z.code not in d.TABLE_18 or z.min_lot is None:
        return []
    row = next(r for r in d.TABLE_18[z.code] if r[1] == z.min_lot)
    lo, hi, _, st, fl, _ = row
    area = int(round((lo + hi) / 2 / 10) * 10)
    street = max(st, z.min_street)
    wid = int(round(area * 0.15 / 5) * 5)
    rem = area - wid
    r = d.compute(d.Parcel(zone=z.code, deed_area=area, street_width=street, widening_area=wid))
    extra = r.floors > fl
    txt = (f"مثال {z.code} با تعریض: سند {area}، مورد مسیر {wid}، گذر {g(street)}. سهم {wid}÷{area} = "
           f"{100 * wid / area:.1f}٪ > 10٪؛ باقیمانده {rem}. مساحت {area} < {g(z.min_lot)} ← جدول 18 ردیف «{g(lo)} تا "
           f"{g(hi)}». تراکم {g(r.far_pct)}٪ × {area} (سند) = {g(r.far_area)}. سطح اشغال (بر اساس مساحت باقیمانده) "
           f"{g(r.coverage_pct)}٪ × {rem} = {g(r.coverage_area)}. مقایسه: {fl} × {g(r.coverage_area)} = "
           f"{g(round(fl * r.coverage_area, 2))} ")
    if extra:
        txt += (f"< {g(r.far_area)} ← طبقه اضافه: {r.floors} طبقه، ارتفاع {r.max_height:.2f} متر. طبقه آخر "
                f"{g(r.far_area)} − {r.floors - 1}×{g(r.coverage_area)} = {g(r.top_floor_area)} مترمربع "
                f"({r.top_floor_pct:.1f}٪). ")
    else:
        txt += f"≥ {g(r.far_area)} ← طبقه اضافه لازم نیست: {r.floors} طبقه، ارتفاع {r.max_height:.2f} متر. "
    txt += (f"زیرزمین {g(r.basement_coverage_pct)}٪ × {rem} = {g(r.basement_coverage_area)}. فضای باز {rem} − "
            f"{g(r.coverage_area)} = {g(r.open_area)} ← {r.max_units} واحد.")
    if r.max_units < r.floors:
        txt += f" واحد کمتر از طبقات ← گام 9."
    if z.family == "R1":
        txt += " پرسش 3-1-7."
    return ["", txt]


def main():
    lines = ["# داده‌های زیرپهنه‌های مسکونی طرح تفصیلی شیراز", "",
             "هر بخش این فایل همه اعداد یک زیرپهنه را دارد. اعداد از موتور محاسبه (density.py) گرفته شده‌اند. "
             "مساحت به مترمربع، عرض گذر و ارتفاع به متر است.", ""]
    for z in d.SUBZONES.values():
        lines += chunk(z) + ["", "---", ""]
    lines += ["## زیرپهنه G21: باغ مسکونی", "",
              "حداقل تفکیک باغ مسکونی 2000 مترمربع است؛ باغ کوچک‌تر ضابطه ندارد.",
              "- 2000 تا کمتر از 3000 مترمربع: تراکم 20٪، سطح اشغال 10٪، حداکثر 4 طبقه",
              "- 3000 تا کمتر از 5000 مترمربع: تراکم 30٪، سطح اشغال 15٪، حداکثر 4 طبقه",
              "- 5000 مترمربع و بیشتر: تراکم 45٪، سطح اشغال 15٪، حداکثر 4 طبقه",
              "- فاصله ساختمان از هر ضلع: 4، 8، 12 و 16 متر به ترتیب برای 1 تا 4 طبقه.",
              "- با استفاده از این مزایا، هر تفکیک بعدی ممنوع است و در سند قید می‌شود.", ""]
    (ROOT / "rag" / "zones.md").write_text("\n".join(lines), encoding="utf-8")
    print("rag/zones.md:", sum(1 for x in lines if x.startswith("## ")), "chunks")


if __name__ == "__main__":
    main()
