"""
موتور محاسبه تراکم مسکونی — طرح تفصیلی شیراز (کمیسیون ماده پنج، چاپ 14-9-94)
Reference implementation of ALGORITHM.md.

Every number below comes from density_residential.md (doc file, printed reading
of slash-decimals applied: doc "20/14" -> 14.20). The readings the planning expert
decided (P1–P8, ALGORITHM.md §6) are built into the logic.

Usage:
    python3 density.py R131 300 10 --widening 40
"""
from __future__ import annotations

import argparse
import dataclasses
import math
import re
import sys
from dataclasses import dataclass, field
from typing import Optional

INF = math.inf

# ---------------------------------------------------------------------------
# 1. Rule data
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Subzone:
    code: str
    family: str                      # R1 | R2 | R2C (complexes) | R1X (indexed)
    far: Optional[float]             # حداکثر تراکم ساختمانی (%)
    floors: Optional[int]            # حداکثر تعداد طبقات مسکونی
    coverage: Optional[float]        # حداکثر سطح اشغال (%)
    min_street: Optional[float]      # حداقل عرض معبر (m); None = no width rule
    max_height: Optional[float]      # حداکثر ارتفاع (m), with basement
    min_subdivision: Optional[float] # حداقل مساحت تفکیک (TBL-02)
    min_lot: Optional[float]         # حداقل مساحت قطعه
    open_per_unit: Optional[float]   # حداقل فضای باز به‌ازای هر واحد (m²)
    status_quo: bool = False
    notes: tuple = ()


def _z(code, fam, far, fl, cov, st, h, sub, lot, op, notes=()):
    return Subzone(code, fam, far, fl, cov, st, h, sub, lot, op, False, notes)


SUBZONES: dict[str, Subzone] = {z.code: z for z in [
    # TBL-17 / ZS-R*  (heights in printed reading)
    _z("R111", "R1", 120, 2, 60, 6, 11.00, 210, 70, 30),
    _z("R121", "R1", 180, 3, 60, 8, 14.20, 300, 250, 25),
    _z("R122", "R1", 240, 4, 60, 10, 17.40, 400, 300, 20,
       ("OI-02: ارتفاع در جدول 17 = 17.40 و در برگه پهنه = 12.40؛ 17.40 به کار رفت",)),
    _z("R131", "R1", 260, 5, 55, 12, 21.60, 500, 350, 20),
    _z("R132", "R1", 280, 6, 50, 16, 23.80, 500, 400, 20),
    Subzone("R211", "R2", None, None, None, None, None, None, None, None, True,
            ("تثبیت الگوی وضع موجود تا تهیه و تصویب طرح ویژه مداخله",)),
    _z("R221", "R2", 200, 4, 55, 10, 17.40, 250, 250, 25),
    _z("R222", "R2", 240, 5, 50, 12, 21.60, 300, 300, 20),
    Subzone("R231", "R2", None, None, None, None, None, None, None, None, True,
            ("تثبیت وضع موجود",)),
    _z("R241", "R2", 300, 9, 35, 24, 33.40, 800, 600, 20),
    _z("R242", "R2", 350, 12, 30, 24, 43.00, 1200, 800, 25, ("نیمه‌پیوسته",)),
    _z("R251", "R2C", 120, 5, 25, None, 21.60, 5000, 2000, 25, ("با ارائه طرح توجیهی و ناپیوسته",)),
    _z("R252", "R2C", 180, 8, 25, None, 30.10, 5000, 2000, 20, ("با ارائه طرح توجیهی و ناپیوسته",)),
    _z("R253", "R2C", 230, 10, 25, None, 36.50, 10000, 5000, 25, ("با ارائه طرح توجیهی و ناپیوسته",)),
    _z("R254", "R2C", 280, 12, 25, None, 43.00, 10000, 5000, 25, ("با ارائه طرح توجیهی و ناپیوسته",)),
    _z("R255", "R2C", 350, None, 25, None, None, 10000, 5000, 25,
       ("ارتفاع نامحدود (نشانه‌های شهری)؛ طرح توجیهی و ناپیوسته",
        "ردیف R255 در جدول 17 سلول ادغام‌شده دارد؛ سطح اشغال 25 فرض شد — با PDF تطبیق شود")),
    # TBL-19  indexed zone (region 1)
    _z("R1-121", "R1X", 240, 4, 60, None, 14.00, 300, 300, None,
       ("پهنه اندیس‌دار جدول 19: 4 طبقه روی زیرزمین؛ سطح اشغال همکف و طبقات 60",
        "حداقل عرض معبر و فضای باز در جدول 19 نیامده")),
]}

# TBL-18: (S_min, S_max, far, min_street, floors, coverage); S_min <= S < S_max
# Garbled doc bounds such as "70> > S140" are read as 70 <= S < 140.
TABLE_18: dict[str, list[tuple]] = {
    "R121": [(70, 140, 120, 6, 2, 60), (140, 250, 150, 8, 3, 60), (250, INF, 180, 8, 3, 60)],
    "R122": [(70, 140, 120, 6, 2, 60), (140, 180, 150, 8, 3, 60), (180, 300, 180, 8, 3, 60),
             (300, INF, 240, 10, 4, 60)],
    "R131": [(70, 140, 110, 6, 2, 55), (140, 180, 145, 8, 3, 55), (180, 250, 165, 8, 3, 55),
             (250, 350, 220, 10, 4, 55), (350, INF, 260, 12, 5, 55)],
    "R132": [(70, 140, 100, 6, 2, 50), (140, 180, 130, 8, 3, 50), (180, 250, 150, 8, 3, 50),
             (250, 350, 200, 10, 4, 50), (350, 400, 240, 12, 5, 50), (400, INF, 280, 16, 6, 50)],
    "R221": [(70, 140, 110, 6, 2, 55), (140, 180, 140, 8, 3, 55), (180, 250, 160, 8, 3, 55),
             (250, INF, 200, 10, 4, 55)],
    "R222": [(70, 140, 100, 6, 2, 50), (140, 180, 130, 8, 3, 50), (180, 250, 150, 8, 3, 50),
             (250, 300, 200, 10, 4, 50), (300, INF, 240, 12, 5, 50)],
}

HEIGHT_PER_FLOOR = 3.2   # A4 (decided): per-floor step for floor counts TBL-17 does not list
OPEN_BY_FLOORS = {2: 30, 3: 25, 4: 20, 5: 20, 6: 20}

# TBL-16: street width -> max residential floors. Used only for inference A3
# (narrow street in a zone without TBL-18 rows); it never caps incentive floors.
TABLE_16 = [(20, 8), (16, 6), (12, 5), (10, 4), (8, 3), (6, 2)]

MIN_STREET = 6           # below this, the street's widening must be settled first
MIN_BUILDABLE_AREA = 70  # below this, no construction (smallest TBL-18 row)
MSG_STREET_BELOW_6 = "ابتدا می‌بایست وضعیت تعریض گذر توسط واحد توسعه معابر تعیین تکلیف گردد."
MSG_AREA_BELOW_70 = "مجاز به ساخت و ساز نیست و توصیه می‌شود با مجاورین تجمیع گردد."
QUESTION_3_1_7 = "آیا مایل به استفاده از شرایط بند 3-1-7 هستید؟"
MSG_UNITS_BELOW_FLOORS = "با توجه به اینکه تعداد واحد مجاز از تعداد طبقه مجاز کمتر است پیشنهاد می‌گردد"
PARKING_CONDITION = "در صورت تامین پارکینگ"
QUESTION_REDUCE_COVERAGE = f"{PARKING_CONDITION}، آیا سطح اشغال کمتر گردد؟"
_COUNT_WORDS = {1: "یک", 2: "دو", 3: "سه", 4: "چهار", 5: "پنج", 6: "شش", 7: "هفت", 8: "هشت",
                9: "نه", 10: "ده", 12: "دوازده"}


def duplex_message(floors: int, units: int) -> str:
    """Floors minus units = duplex units needed; each duplex joins two floors into one unit."""
    d = floors - units
    if 2 * d <= floors:
        part = (f"{_COUNT_WORDS.get(2 * d, 2 * d)} طبقه آخر بصورت دوبلکس" if d == 1 else
                f"{_COUNT_WORDS.get(2 * d, 2 * d)} طبقه آخر بصورت {_COUNT_WORDS.get(d, d)} واحد دوبلکس")
    else:
        part = "طبقات بصورت واحدهای چندطبقه (دوبلکس یا تریپلکس)"
    return f"{MSG_UNITS_BELOW_FLOORS} {part} طراحی گردد."
# Shown when the answer ends with a question to the applicant, and whenever one of the
# R131/300/150 fixes (full top floor, single A6 value, 3-1-7 withheld) shapes the result.
MSG_EXPERT_CHECK = "جهت اطمینان از صحت این پاسخ به مراجعه کارشناس توصیه می‌شود."
MSG_WIDENING_SHORTFALL = ("ضابطه پلاک بر اساس مساحت پس از عقب‌نشینی محاسبه می‌گردد "
                          "و برای جبران خسارت به واحد املاک مراجعه گردد.")

R1_LADDER = ["R111", "R121", "R122", "R131", "R132"]   # 2-11-12 class order
MIN_UNIT_AREA = 50                                      # 3-1-6
NO_BASEMENT_HEIGHT_CUT = 1.5                            # TBL-17 footnote
PARAPET = (0.8, 1.0)                                    # 3-1-33 تبصره 1


def _heights_by_floors() -> dict:
    """Floor count -> height from the TBL-17 zones whose height follows the plan's own rule
    (each floor = the floor below + 3.2 m, from R111's 11.00 m at 2 floors).

    Some approved heights break that rule (R131, R222, R251: 21.60 for 5 floors instead of 20.60;
    R252: 30.10 instead of 30.20; R253: 36.50 instead of 36.60). They still apply to their own zone
    at its own floor count, as approved, but are not used to derive heights for other floor counts."""
    base = SUBZONES["R111"]
    out = {}
    for z in SUBZONES.values():
        if z.floors and z.max_height and z.family != "R1X":
            expected = base.max_height + (z.floors - base.floors) * HEIGHT_PER_FLOOR
            if abs(z.max_height - expected) < 0.01:
                out.setdefault(z.floors, z.max_height)
    return dict(sorted(out.items()))


HEIGHT_BY_FLOORS = _heights_by_floors()   # {2: 11.0, 3: 14.2, 4: 17.4, 6: 23.8, 9: 33.4, 12: 43.0}


def height_for_floors(floors: int) -> tuple:
    """A4 (decided): height of a correctly calculated TBL-17 zone with the same floor count; if none,
    the nearest such floor count (the lower one on a tie) ± 3.2 m per floor. Returns (height, explanation)."""
    if floors in HEIGHT_BY_FLOORS:
        return HEIGHT_BY_FLOORS[floors], f"ارتفاع زیرپهنه {floors} طبقه در جدول 17"
    near = min(HEIGHT_BY_FLOORS, key=lambda f: (abs(f - floors), f))
    diff = floors - near
    h = round(HEIGHT_BY_FLOORS[near] + diff * HEIGHT_PER_FLOOR, 2)
    sign = "+" if diff > 0 else "−"
    return h, (f"{floors} طبقه در جدول 17 با ارتفاع درست نیامده؛ نزدیک‌ترین: {near} طبقه = {HEIGHT_BY_FLOORS[near]:g} متر "
               f"{sign} {abs(diff)} × {HEIGHT_PER_FLOOR:g} = {h:g} متر")


def pct(x: float) -> str:
    """Percent with at most one decimal, no trailing .0 (55 -> "55٪", 47.92 -> "47.9٪")."""
    return f"{round(x, 1):g}٪"


def cov_text(area: float, base: float) -> str:
    """A coverage area together with its percent of the coverage base, as the tables state it."""
    return f"{area:g} مترمربع ({pct(area / base * 100)})"


def realizable(far_area: float, floors: int, coverage_area: float) -> float:
    """FAR area buildable with this many floors × coverage; a shortfall under 0.1 m² is rounding, not a loss."""
    built = floors * coverage_area
    return far_area if far_area - built < 0.1 else round(built, 2)


def floors_by_street(width: float) -> Optional[int]:
    for w_min, fl in TABLE_16:
        if width >= w_min:
            return fl
    return None


# ---------------------------------------------------------------------------
# 2. Input / output
# ---------------------------------------------------------------------------


@dataclass
class Parcel:
    zone: str
    deed_area: float                     # مساحت سند (اصلاح‌شده طبق 2-9-23)
    street_width: float                  # عرض گذر پیشنهادی طرح (m)؛ برای چندبر: عریض‌ترین
    widening_area: float = 0.0           # مساحتی از پلاک که در طرح تعریض (مورد مسیر) است
    has_basement: bool = True
    parking_ok: bool = True              # 3-1-2 + 3-1-6
    in_garden_protection: bool = False   # محدوده استحفاظی باغات (استثنای 2-11-12)
    in_heritage_area: bool = False       # 2-11-12 تبصره
    in_worn_fabric: bool = False         # بافت فرسوده (2-11-13)
    merged_parcels: int = 1              # تعداد قطعات تجمیع‌شده
    desired_units: Optional[int] = None
    ramp_open_area: float = 0.0          # رمپ در فضای باز (3-1-33 تبصره 2)
    use_3_1_7: bool = False              # مالک از 3-1-7 استفاده می‌کند: +1 طبقه با کاهش سطح اشغال
    reduce_coverage_for_units: bool = False  # 3-1-5: سطح اشغال کم شود تا فضای باز واحد بیشتری تأمین شود
    deed_matches_site: bool = True       # 2-9-23


@dataclass
class Result:
    status: str                          # ok | status_quo | special_plan | not_covered
    zone: str
    applied_rule: str = ""               # which row/zone produced the numbers
    area_density_base: float = 0.0
    area_coverage_base: float = 0.0
    far_pct: Optional[float] = None
    far_area: Optional[float] = None             # زیربنای مجاز محسوب در تراکم
    far_area_realizable: Optional[float] = None  # با سقف طبقات × سطح اشغال
    coverage_pct: Optional[float] = None
    coverage_area: Optional[float] = None
    basement_coverage_area: Optional[float] = None
    basement_coverage_pct: Optional[float] = None
    floors: Optional[int] = None
    floors_if_coverage_reduced: Optional[int] = None   # 3-1-7
    top_floor_area: Optional[float] = None      # 2-9-24 ب: زیربنای طبقه آخر (باقیمانده تراکم)
    top_floor_pct: Optional[float] = None       # همان، به درصد مبنای سطح اشغال
    units_offer: Optional[tuple] = None         # (واحد، سطح اشغال) اگر کاهش سطح اشغال واحد بیشتری بدهد
    max_height: Optional[float] = None
    open_per_unit: Optional[float] = None
    open_area: Optional[float] = None
    max_units: Optional[int] = None
    trace: list = field(default_factory=list)    # (rule id, text)
    flags: list = field(default_factory=list)    # warnings needing human judgment
    messages: list = field(default_factory=list) # notices shown to the applicant (e.g. street < 6 m)

    def log(self, rule: str, text: str):
        self.trace.append((rule, text))

    def flag(self, text: str):
        self.flags.append(text)


# ---------------------------------------------------------------------------
# 3. Algorithm
# ---------------------------------------------------------------------------


def compute(p: Parcel) -> Result:
    if p.zone[:1] in ("S", "M"):
        r = Result("not_covered", p.zone)
        r.log("3-2-3 / 3-3", "پهنه فعالیت/مختلط: تراکم در فایل غیرمسکونی است؛ برای مسکونی سطح اشغال 60٪، "
                             "طبقات پهنه S و فضای باز پهنه همتراز (جدول 17) اعمال می‌شود.")
        return r
    if p.zone == "G21":
        return garden_residential(p.deed_area)
    if p.zone not in SUBZONES:
        raise ValueError(f"کد زیرپهنه ناشناخته: {p.zone}")
    z = SUBZONES[p.zone]
    r = Result("ok", z.code)
    for n in z.notes:
        r.flag(n)

    # Step 1 — status-quo zones
    if z.status_quo:
        r.status = "status_quo"
        r.log("TBL-17", z.notes[0])
        return r

    # Step 2 — area bases (2-9-23, 2-9-24); shared (مشاعی) land is out of scope, so 2-9-22 is not applied
    if not p.deed_matches_site:
        r.flag("2-9-23: مساحت سند با وضع موجود مغایرت دارد؛ پیش از صدور پروانه سند اصلاح شود.")
    a_den = a_cov = p.deed_area
    widening_case = None
    if p.widening_area > 0:
        share = p.widening_area / p.deed_area
        widening_case = "b" if share > 0.10 else "a"   # P2 (decided): exactly 10% is case "a"
        if widening_case == "a":
            r.log("2-9-24 الف", f"سهم تعریض {share * 100:.1f}٪ (≤10٪): سطح اشغال و تراکم بر اساس سند اولیه.")
        else:
            a_cov = min(a_cov, p.deed_area - p.widening_area)
            r.log("2-9-24 ب", f"سهم تعریض {share * 100:.1f}٪ (>10٪): سطح اشغال بر اساس باقیمانده "
                              f"({a_cov:g})، تراکم بر اساس سند ({a_den:g})؛ تا یک طبقه اضافه مجاز.")
    r.area_density_base, r.area_coverage_base = a_den, a_cov
    s = a_den   # P1 (decided): TBL-17 thresholds and TBL-18 rows always use the deed area

    # Step 3 — lots over one hectare in R1 (except R111): adaptation plan
    if z.family == "R1" and z.code != "R111" and p.deed_area > 10000:
        r.status = "special_plan"
        r.coverage_pct = 25
        r.log("2-11-14 / TBL-15", "قطعه بیش از 1 هکتار در R1: نیازمند طرح انطباق و تصویب کمیسیون ماده پنج؛ "
                                  "سطح اشغال حداکثر 25٪، حداقل عرض گذر 36 متر؛ تراکم/طبقات/ارتفاع بر اساس طرح انطباق.")
        if p.street_width < 36:
            r.flag("عرض گذر کمتر از 36 متر است (شرط جدول 15).")
        return r
    if z.family == "R2C":
        r.flag("مجتمع مسکونی: ارائه طرح توجیهی الزامی است (جدول 17).")

    # Step 4 — TBL-17 thresholds first; TBL-18 only if area or street falls short (3-1-2, 3-1-3); TBL-16 is not used
    row = _select_row(z, s, p.street_width, r)
    if row is None:
        r.status = "not_covered"
        return r
    zone_used, far, floors, cov, label = row
    r.applied_rule = label

    # Step 5 — incentives
    bonus_floors_far = 0.0
    if z.family == "R1":
        res = _incentive_large_lot(z, p, r, current=(zone_used, far, floors, cov, label))
        if res:
            zone_used, far, floors, cov, label, bonus_floors_far = res
            r.applied_rule = label
    # P7 (decided): never stacks with 2-11-12, which excludes merged lots
    if p.in_worn_fabric and p.merged_parcels > 2:
        if p.deed_area < 210:
            r.log("2-11-13", "مساحت تجمیعی کمتر از 210 متر است؛ تشویق تجمیع تعلق نمی‌گیرد.")
        else:
            extra = p.merged_parcels - 2
            raw = 10 * extra   # P5 (decided): +10 percentage points of FAR per extra parcel
            bonus = min(raw, cov)
            far += bonus
            r.log("2-11-13", f"تجمیع {p.merged_parcels} قطعه در بافت فرسوده: +{bonus:g} واحد درصد تراکم "
                             f"(سقف یک طبقه = {cov:g}٪).")
            r.flag("تراکم تشویقی 2-11-13 طبقه اضافه تعریف نکرده؛ ممکن است با سقف طبقات قابل تحقق نباشد.")
    far += bonus_floors_far

    # Step 6 — floors (from TBL-17/18 only)
    base_floors = floors
    coverage_area = round(cov / 100 * a_cov, 2)
    far_area = round(far / 100 * a_den, 2)

    extra_widening_floor = 0
    if widening_case == "b" and coverage_area * floors < far_area:
        extra_widening_floor = 1
        r.log("2-9-24 ب", "یک طبقه اضافه برای رسیدن به تراکم نهایی (با رعایت حقوق مجاورین).")
        if coverage_area * (floors + 1) < far_area - 1e-6:
            r.log("2-9-24 ب", f"با {floors + 1} طبقه × سطح اشغال {cov_text(coverage_area, a_cov)} هنوز به زیربنای تراکم "
                              f"{far_area:g} (بر اساس مساحت سند) نمی‌رسد.")
            r.messages.append(MSG_WIDENING_SHORTFALL)
    floors += extra_widening_floor

    table_cov = cov   # coverage % before any 3-1-7 reduction (basement still uses this)
    needs_expert = False   # set by the three R131/300/150 fixes; see MSG_EXPERT_CHECK
    # 3-1-7 trades coverage for one more floor under the same FAR. If FAR ÷ (floors + 1) is not
    # below the coverage, nothing is traded and "yes" would only add floor area, so it is not offered.
    lowers_coverage = far_area / (floors + 1) < coverage_area - 1e-6
    if z.family == "R1" and not lowers_coverage:
        needs_expert = True
        r.log("3-1-7", f"بند 3-1-7 اعمال نمی‌شود: {far_area:g} ÷ {floors + 1} = {far_area / (floors + 1):.1f} "
                       f"از سطح اشغال {cov_text(coverage_area, a_cov)} کمتر نیست، پس سطح اشغال کاهش نمی‌یابد.")
    elif z.family == "R1":
        if p.use_3_1_7:
            floors += 1
            new_cov_area = min(coverage_area, round(far_area / floors, 2))
            r.log("3-1-7", f"به انتخاب مالک: {floors} طبقه؛ سطح اشغال از {cov_text(coverage_area, a_cov)} "
                           f"به {cov_text(new_cov_area, a_cov)} کاهش یافت تا زیربنا از سقف تراکم {far_area:g} بیشتر نشود.")
            coverage_area = new_cov_area
            cov = round(coverage_area / a_cov * 100, 2)
        else:
            r.floors_if_coverage_reduced = floors + 1
            r.log("3-1-7", f"در صورت کاهش سطح اشغال، تا {floors + 1} طبقه "
                           f"(با همان سقف تراکم) مجاز است.")

    # Step 7 — height
    h = SUBZONES[zone_used].max_height
    if floors != SUBZONES[zone_used].floors:
        h, how = height_for_floors(floors)
        r.log("TBL-17 / A4", f"ارتفاع برای {floors} طبقه: {how}.")
    if h is not None and not p.has_basement:
        h -= NO_BASEMENT_HEIGHT_CUT
        r.log("TBL-17 *", "بدون زیرزمین: 1.5 متر از حداکثر ارتفاع کسر شد.")
    if p.in_heritage_area:
        r.flag("2-11-12 تبصره: در حریم میراث، اگر ضوابط ارتفاعی میراث فرهنگی کمتر باشد ملاک است.")

    # Step 8 — areas, basement, open space, units
    r.far_pct = far
    r.far_area = far_area = round(far / 100 * a_den, 2)
    r.floors, r.max_height = floors, h

    op = SUBZONES[zone_used].open_per_unit
    if op is None or base_floors != SUBZONES[zone_used].floors:
        # A6 (approved): where the plan is silent, the smaller per-unit value wins
        candidates = {v for v in (op, OPEN_BY_FLOORS.get(base_floors)) if v is not None}
        if candidates:
            new_op = min(candidates)
            if len(candidates) > 1:
                pick = (f"از میان {' و '.join(f'{v:g}' for v in sorted(candidates))} مترمربع، "
                        f"سرانه کمتر ({new_op:g}) ملاک است.")
            else:
                needs_expert = True
                pick = f"{new_op:g} مترمربع ملاک است."
            r.log("TBL-17 / A6", f"حداقل فضای باز هر واحد برای {base_floors} طبقه در ضوابط نیامده؛ {pick}")
            op = new_op
    r.open_per_unit = op

    def units_for(cov_area):
        open_area = round(a_cov - cov_area - p.ramp_open_area, 2)
        real = realizable(far_area, floors, cov_area)
        u_open = math.floor(open_area / op) if op else None
        u_size = math.floor(real / MIN_UNIT_AREA)
        return open_area, real, u_open, u_size, min(u for u in (u_open, u_size) if u is not None)

    # 3-1-5: the largest unit count up to the floor count that a lower coverage still allows
    # without losing FAR (coverage × floors ≥ FAR area); otherwise one more unit at some FAR loss.
    units_now = units_for(coverage_area)[4]
    offer = None
    if op and units_now < floors:
        for n in range(floors, units_now, -1):
            c = round(a_cov - p.ramp_open_area - n * op, 2)
            if c > 0 and c * floors >= far_area - 1e-6 and units_for(c)[4] >= n:
                offer = (n, c)
                break
        if offer is None:
            c = round(a_cov - p.ramp_open_area - (units_now + 1) * op, 2)
            if c > 0 and units_for(c)[4] >= units_now + 1:
                offer = (units_now + 1, c)
    if p.reduce_coverage_for_units and offer:
        n, c = offer
        r.log("3-1-5", f"به انتخاب مالک: سطح اشغال از {cov_text(coverage_area, a_cov)} به {cov_text(c, a_cov)} کاهش یافت تا فضای باز "
                       f"{n} واحد ({n}×{op:g}) تأمین شود.")
        coverage_area = c
        cov = round(c / a_cov * 100, 2)
    elif offer:
        r.units_offer = offer

    r.coverage_pct, r.coverage_area = cov, coverage_area
    r.far_area_realizable = realizable(far_area, floors, coverage_area)
    if r.far_area_realizable < far_area - 1e-6:
        r.flag(f"{far_area - r.far_area_realizable:.1f} مترمربع از تراکم با {floors} طبقه × سطح اشغال "
               f"{coverage_area:.1f} قابل تحقق نیست.")
    if extra_widening_floor:
        # 2-9-24 ب: the extra floor only carries what is left of the FAR, so it is smaller than the floors below
        below = floors - 1
        left = round(far_area - below * coverage_area, 2)
        r.top_floor_area = round(max(0.0, min(coverage_area, left)), 2)
        r.top_floor_pct = round(r.top_floor_area / a_cov * 100, 2)
        if left >= coverage_area - 1e-6:
            needs_expert = True
            r.log("2-9-24 ب", f"باقیمانده تراکم پس از {below} طبقه = {far_area:g} − {below}×{coverage_area:g} = {left:g} مترمربع، "
                              f"که از یک طبقه کمتر نیست؛ پس طبقه آخر هم کامل است: {cov_text(r.top_floor_area, a_cov)}.")
        else:
            r.log("2-9-24 ب", f"زیربنای طبقه آخر = {far_area:g} − {below}×{coverage_area:g} = {cov_text(r.top_floor_area, a_cov)}؛ "
                              f"طبقات پایین‌تر هر کدام {cov_text(coverage_area, a_cov)}.")
    b_pct = table_cov + 10   # P6 (decided): coverage + 10 percentage points, e.g. 60 -> 70
    r.basement_coverage_area = b_pct / 100 * a_cov
    r.basement_coverage_pct = b_pct
    r.log("3-1-10", f"زیرزمین برای پارکینگ تا {b_pct:g}٪ (با رمپ) = {r.basement_coverage_area:.1f} مترمربع.")

    r.open_area, _, units_open, units_size, r.max_units = units_for(coverage_area)
    r.log("3-1-5 / 3-1-6", f"سقف واحد: فضای باز {r.open_area:.1f}÷{op} = {units_open}، "
                           f"حداقل 50 مترمربع = {units_size} ← {r.max_units} واحد.")
    if p.desired_units and p.desired_units > r.max_units:
        r.flag(f"{p.desired_units} واحد درخواستی بیش از سقف {r.max_units} است؛ طبق 3-1-5 تعداد واحد یا تراکم کاهش یابد.")
    if not p.parking_ok:
        r.flag("3-1-2: استفاده از این تراکم منوط به تأمین پارکینگ (حداقل یک واحد به‌ازای هر واحد مسکونی) است.")
    if r.max_units < floors:
        r.messages.append(duplex_message(floors, r.max_units))
        if r.units_offer:
            # 3-1-6: every unit needs a parking space, which on many such lots cannot be provided
            n, c = r.units_offer
            now, after = r.far_area_realizable, realizable(far_area, floors, c)
            tail = ("؛ زیربنای قابل ساخت تغییر نمی‌کند." if now - after < 0.1
                    else f"؛ زیربنای قابل ساخت از {now:g} به {after:g} مترمربع کاهش می‌یابد.")
            r.messages.append(f"{PARKING_CONDITION} ({n} واحد پارکینگ): با کاهش سطح اشغال به {cov_text(c, a_cov)}، "
                              f"سرانه فضای باز برای {n} واحد تامین می‌گردد{tail}")
            r.log("3-1-5 / 3-1-6", f"با کاهش سطح اشغال به {cov_text(c, a_cov)}، تا {n} واحد مجاز است، "
                                   f"به شرط تامین {n} واحد پارکینگ{tail}")
    if z.family == "R1":
        r.log("3-1-33", "اگر پارکینگ در زیرزمین تأمین شود، مازاد پیلوت تا سطح اشغال همکف می‌تواند مسکونی شود.")
    r.log("3-1-8", "تعداد طبقات از اولین طبقه مسکونی روی زیرزمین یا پیلوت شمرده می‌شود.")
    # A question to the applicant follows (3-1-7 or lower coverage), or a fix above shaped the result
    if needs_expert or r.floors_if_coverage_reduced or r.units_offer:
        r.messages.append(MSG_EXPERT_CHECK)
    return r


def _select_row(z: Subzone, s: float, w: float, r: Result):
    """Return (zone_code, far, floors, coverage, label) or None."""
    # Hard stops before any table: street under 6 m, lot under 70 m².
    if w < MIN_STREET:
        r.log("3-1-2", f"عرض گذر {w:g} متر کمتر از {MIN_STREET} متر است.")
        r.messages.append(MSG_STREET_BELOW_6)
    if s < MIN_BUILDABLE_AREA:
        r.log("3-1-3", f"مساحت {s:g} کمتر از {MIN_BUILDABLE_AREA} مترمربع است.")
        r.messages.append(MSG_AREA_BELOW_70)
    if r.messages:
        return None
    # First test the lot against the TBL-17 thresholds (min lot area and min street width).
    area_ok = z.min_lot is None or s >= z.min_lot
    street_ok = z.min_street is None or w >= z.min_street
    if area_ok and street_ok:
        r.log("TBL-17", f"مساحت {s:g} ≥ {z.min_lot or 0:g} و عرض گذر {w:g} ≥ {z.min_street or 0:g}: "
                        f"ضابطه پایه {z.code} — تراکم {z.far}٪، {z.floors or 'نامحدود'} طبقه، سطح اشغال {z.coverage}٪.")
        return z.code, z.far, z.floors, z.coverage, f"TBL-17 {z.code}"
    short = []
    if not area_ok:
        short.append(f"مساحت {s:g} < {z.min_lot:g}")
    if not street_ok:
        short.append(f"عرض گذر {w:g} < {z.min_street:g}")
    r.log("3-1-2 / TBL-17", "حدنصاب جدول 17 احراز نشد (" + "، ".join(short) + ").")

    if z.code in TABLE_18:
        rows = [row for row in TABLE_18[z.code] if s >= row[0]]
        by_area = max(rows, key=lambda x: x[0])
        ok = [row for row in rows if w >= row[3]]
        if not ok:
            r.flag(f"عرض گذر {w:g} حتی برای کوچک‌ترین ردیف جدول 18 کافی نیست.")
            return None
        row = max(ok, key=lambda x: x[2])
        lo, hi, far, st, fl, cov = row
        r.log("3-1-3 / TBL-18", f"مساحت {s:g}: ردیف [{lo:g}، {hi:g}) ← تراکم {by_area[2]}٪.")
        if row is not by_area:
            r.log("3-1-2", f"عرض گذر {w:g} کمتر از {by_area[3]} است؛ ردیف پایین‌تر با تراکم {far}٪ اعمال شد.")
        return z.code, far, fl, cov, f"TBL-18 {z.code} [{lo:g}–{hi:g})"

    # zones without TBL-18
    if z.min_lot is not None and s < z.min_lot:
        r.log("3-1-3", f"مساحت {s:g} کمتر از حداقل قطعه {z.code} ({z.min_lot:g}) است و جدول کاهش ندارد.")
        r.flag("ضابطه کاهش برای این زیرپهنه در طرح نیامده؛ تصمیم کمیسیون لازم است.")
        return None
    # only the street is short, and TBL-18 has no rows for this zone: inference A3
    far, fl, cov = z.far, z.floors, z.coverage
    t16 = floors_by_street(w)
    new_fl = t16 if fl is None else min(fl, t16)
    new_far = min(far, new_fl * cov)
    r.log("3-1-2 / 3-1-4", f"عرض گذر {w:g} < {z.min_street:g}: طبقات {new_fl} (جدول 16)، تراکم {new_far:g}٪ "
                           f"(= طبقات × سطح اشغال).")
    r.flag("کاهش تراکم بر اساس «طبقات × سطح اشغال» استنتاج است، نه متن صریح (A3).")
    return z.code, new_far, new_fl, cov, f"TBL-17 {z.code} (کاهش‌یافته با عرض گذر)"


def _incentive_large_lot(z: Subzone, p: Parcel, r: Result, current):
    """2-11-12: lots >= 3x / 5x min subdivision climb 1 / 2 classes, or get extra floors at the top."""
    if p.in_garden_protection:
        r.log("2-11-12", "در محدوده استحفاظی باغات، تشویق قطعات بزرگ اعمال نمی‌شود.")
        return None
    if p.merged_parcels > 1:
        # P7 (decided): 2-11-12 rewards NOT subdividing a large lot; a lot made by merging parcels is excluded
        r.log("2-11-12", f"قطعه حاصل تجمیع {p.merged_parcels} پلاک است؛ تشویق 2-11-12 برای ممانعت از تفکیک است "
                         "و شامل پلاک تجمیعی نمی‌شود.")
        return None
    if z.code not in R1_LADDER:
        return None
    ratio = p.deed_area / z.min_subdivision
    steps = 2 if ratio >= 5 else 1 if ratio >= 3 else 0
    if not steps:
        return None
    i = R1_LADDER.index(z.code)
    top = len(R1_LADDER) - 1
    width = p.street_width
    if i == top:
        # extra floors equal to the last floor's area
        k = steps
        r.log("2-11-12", f"مساحت {ratio:.1f} برابر حد نصاب تفکیک؛ پهنه رده آخر: {k} طبقه تشویقی "
                         f"(هر کدام = زیربنای آخرین طبقه).")
        return z.code, z.far, z.floors + k, z.coverage, f"2-11-12 {z.code}+{k} طبقه", k * z.coverage
    target = None
    for j in range(min(i + steps, top), i, -1):
        t = SUBZONES[R1_LADDER[j]]
        if width >= t.min_street:
            target = t
            break
    if target is None:
        r.log("2-11-12", "مساحت شرایط تشویق را دارد ولی عرض گذر برای پهنه بالاتر کافی نیست.")
        return None
    if R1_LADDER.index(target.code) - i < steps:
        r.log("2-11-12", f"به دلیل عرض گذر یا «تا دو رده بالاتر»، فقط تا {target.code} ارتقا ممکن است.")
    r.log("2-11-12", f"مساحت {ratio:.1f} برابر حد نصاب تفکیک: ضابطه {target.code} "
                     f"(تراکم {target.far}٪، سطح اشغال {target.coverage}٪) اعمال شد.")
    # A5 (approved): the target zone's floors, height, open space per unit and street minimum all apply
    r.log("2-11-12 / A5", f"طبقات، ارتفاع، فضای باز هر واحد و حداقل عرض گذر نیز از ضوابط {target.code} است.")
    if p.in_heritage_area:
        r.flag("2-11-12 تبصره: ضوابط ارتفاعی میراث فرهنگی ممکن است تشویق را محدود کند.")
    return target.code, target.far, target.floors, target.coverage, f"2-11-12 → {target.code}", 0.0


# ---------------------------------------------------------------------------
# 4. Garden-residential (G21, 3-4-14-2)
# ---------------------------------------------------------------------------


def garden_residential(area: float, previously_subdivided: bool = False) -> Result:
    r = Result("ok", "G21")
    r.area_density_base = r.area_coverage_base = area
    if area >= 5000:
        far, cov, rule = 45, 15, "3-4-14-2-2 (2)"
    elif area >= 3000:
        far, cov, rule = 30, 15, "3-4-14-2-2 (1)"
    elif area >= 2000 or previously_subdivided:
        far, cov, rule = 20, 10, "3-4-14-2-1"
    else:
        r.status = "not_covered"
        r.log("3-4-14-2-1", "حداقل تفکیک باغ مسکونی 2000 مترمربع است.")
        return r
    r.far_pct, r.coverage_pct = far, cov
    r.far_area, r.coverage_area = far / 100 * area, cov / 100 * area
    r.floors = 4
    r.log(rule, f"تراکم {far}٪، سطح اشغال {cov}٪؛ حداکثر 4 طبقه؛ فاصله از هر ضلع: 4/8/12/16 متر برای 1 تا 4 طبقه.")
    if previously_subdivided and area < 2000 and r.coverage_area < 150:
        r.coverage_area = 150
        r.log("3-4-14-2-2 تبصره 1", "قطعه تفکیکی قبلی: تا 150 مترمربع سطح اشغال در دو طبقه و یک زیرزمین مجاز است.")
        r.floors = 2
    r.far_area_realizable = min(r.far_area, r.floors * r.coverage_area)
    r.flag("تبصره 4: با استفاده از مزایای قطعات بزرگ‌تر هر تفکیک بعدی ممنوع و در سند قید می‌شود.")
    return r


# ---------------------------------------------------------------------------
# 5. Counted floor area of a design (checks a design against far_area)
# ---------------------------------------------------------------------------

# space kind -> (fraction counted, rule)
COUNTED = {
    "residential": (1.0, "1-15"),
    "private_storage": (1.0, "2-9-2 تبصره"),
    "balcony_1side_closed": (1 / 2, "2-9-1"),
    "balcony_2sides_closed": (2 / 3, "2-9-1"),
    "balcony_enclosed": (1.0, "2-9-1"),
    "stair_system": (0.0, "1-15"),
    "emergency_stair": (0.0, "2-9-19"),
    "common_parking_storage_utility": (0.0, "1-15 / 2-9-2 (در حد سطح اشغال)"),
    "ground_recess_entry": (0.0, "2-9-18 (اختلاف ارتفاع ≤ 0.6 متر)"),
    "cooler_cover": (0.0, "2-9-4"),
    "ramp_open": (0.0, "2-4-1-16"),
    "yard_toilet": (0.0, "3-1-20 (حداکثر 3 مترمربع)"),
}


def counted_area(spaces: list[dict], lot_area: float, coverage_area: float) -> tuple[float, list]:
    """spaces: [{"kind": ..., "area": m², "level": "basement|pilot|floor"}]. Returns (counted m², log)."""
    total, log = 0.0, []
    excluded_parking = 0.0
    for sp in spaces:
        kind, a = sp["kind"], sp["area"]
        if kind == "patio":            # 2-6-5 / 1-14
            frac, rule = (0.0, "2-6-5 (>24)") if a > 24 else (1.0, "1-14 (≤24)")
        elif kind == "light_well":     # 1-14
            frac, rule = (1.0, "1-14 (<24)") if a < 24 else (0.0, "2-6-5 (≥24)")
        elif kind == "back_yard":      # 1-14
            frac, rule = (1.0, "1-14 (<10)") if a < 10 else (0.0, "1-14 (≥10)")
        elif kind == "north_yard":     # 2-6-4
            frac, rule = (1.0, "2-6-4 (<6٪ زمین)") if a < 0.06 * lot_area else (0.0, "2-6-4 (>6٪ زمین)")
        elif kind == "yard_toilet" and a > 3:
            frac, rule = (a - 3) / a, "3-1-20 (مازاد بر 3 مترمربع)"
        elif kind == "common_parking_storage_utility":
            room = max(0.0, coverage_area - excluded_parking) if sp.get("level") != "basement" else INF
            free = min(a, room)
            excluded_parking += free if sp.get("level") != "basement" else 0
            frac, rule = (a - free) / a if a else 0, "2-9-2 (مازاد بر سطح اشغال محسوب)"
        else:
            frac, rule = COUNTED[kind]
        total += a * frac
        log.append((kind, a, round(a * frac, 2), rule))
    return total, log


def storage_limit(useful_area: float) -> float:
    """3-1-17: max storage per unit."""
    return 12.0 if useful_area < 200 else 0.10 * useful_area


# ---------------------------------------------------------------------------
# 6. Text for a language model (q_demo)
# ---------------------------------------------------------------------------

_INTERNAL_CODE = re.compile(r"\s*/?\s*\b(?:A\d+|P\d+|OI-\d+)\b")
# Internal inference codes that stand for a clause of their own, named in words for the reader
_CODE_NAMES = {"A3": "عرض گذر کم بدون جدول 18", "A4": "ارتفاع برای تعداد طبقات دیگر",
               "A5": "ضوابط پهنه مقصد تشویق", "A6": "فضای باز در موارد مسکوت"}


def _clause(rule: str) -> str:
    """Trace rule id for readers: TBL-18 -> جدول 18, inference codes named in words, others dropped."""
    names = [_CODE_NAMES[c] for c in re.findall(r"\bA\d+\b", rule) if c in _CODE_NAMES]
    rule = _INTERNAL_CODE.sub("", rule).strip(" /")
    rule = re.sub(r"\bTBL-(\d+)\b", r"جدول \1", rule)
    rule = f"بند {rule}" if rule and rule[0].isdigit() else rule
    return "، ".join(x for x in [rule, *names] if x)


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
    if p.in_garden_protection:
        out.append("- در محدوده استحفاظی باغات")
    if not p.has_basement:
        out.append("- بدون زیرزمین")
    if p.use_3_1_7:
        out.append("- با استفاده از بند 3-1-7")
    if p.reduce_coverage_for_units:
        out.append("- با کاهش سطح اشغال برای واحد بیشتر")

    if r.status != "ok" or r.far_pct is None:
        out += ["", "مراحل محاسبه:"]
        out += [f"{i}. [{_clause(rule)}] {text}" for i, (rule, text) in enumerate(r.trace, 1)]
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
    if r.max_height is not None:
        out.append(f"- حداکثر ارتفاع: {r.max_height:.2f} متر، به‌اضافه 0.8 تا 1 متر جان‌پناه")
    out += [f"- سطح اشغال زیرزمین: {_num(r.basement_coverage_pct)}٪ = {_num(r.basement_coverage_area)} مترمربع",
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
            height = f"، ارتفاع {a.max_height:.2f} متر" if a.max_height is not None else ""
            out += ["", f"{heading}: تراکم {_num(a.far_pct)}٪ = {_num(a.far_area)}، {_coverage_label(a)} "
                        f"{_num(a.coverage_pct)}٪ = {_num(a.coverage_area)}، {a.floors} طبقه{height}، "
                        f"{a.max_units} واحد."]
    return "\n".join(out)


# ---------------------------------------------------------------------------
# 7. CLI
# ---------------------------------------------------------------------------


def report(r: Result) -> str:
    f = lambda v, u="": "—" if v is None else (f"{v:,.1f}{u}" if isinstance(v, float) else f"{v}{u}")
    # 2-9-24 ب: coverage was computed on the remainder after the setback, so say so
    cov_label = ("سطح اشغال (بر اساس مساحت باقیمانده)"
                 if r.area_coverage_base and r.area_coverage_base < r.area_density_base else "سطح اشغال")
    out = [f"زیرپهنه: {r.zone}   وضعیت: {r.status}   ضابطه اعمال‌شده: {r.applied_rule}",
           f"مبنای تراکم: {f(r.area_density_base)}   مبنای سطح اشغال: {f(r.area_coverage_base)}",
           f"تراکم: {f(r.far_pct, '٪')} = {f(r.far_area)} m²  (قابل تحقق: {f(r.far_area_realizable)} m²)",
           f"{cov_label}: {f(r.coverage_pct, '٪')} = {f(r.coverage_area)} m²   "
           f"زیرزمین: {f(r.basement_coverage_pct, '٪')} = {f(r.basement_coverage_area)} m²",
           f"طبقات: {f(r.floors)}   با کاهش سطح اشغال: {f(r.floors_if_coverage_reduced)}   "
           f"ارتفاع: {f(r.max_height, ' m')} (+0.8 تا 1 متر جان‌پناه)",
           f"فضای باز/واحد: {f(r.open_per_unit)}   فضای باز: {f(r.open_area)} m²   سقف واحد: {f(r.max_units)}"]
    if r.top_floor_area is not None:
        out.insert(5, f"زیربنای طبقه آخر (2-9-24 ب): {f(r.top_floor_pct, '٪')} = {f(r.top_floor_area)} m²   "
                      f"طبقات پایین‌تر: هر کدام {f(r.coverage_pct, '٪')} = {f(r.coverage_area)} m²")
    out.append("")
    if r.messages:
        out += ["پیام:"] + [f"  ● {x}" for x in r.messages] + [""]
    out += ["مسیر محاسبه:"]
    out += [f"  [{rule}] {t}" for rule, t in r.trace]
    if r.flags:
        out += ["", "نیازمند بررسی کارشناس:"] + [f"  ⚠ {x}" for x in r.flags]
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description="محاسبه ضوابط ساخت‌وساز پلاک مسکونی — طرح تفصیلی شیراز")
    ap.add_argument("zone", choices=list(SUBZONES), metavar="zone", help="کد پهنه، مثلاً R131")
    ap.add_argument("area", type=float, help="مساحت سند")
    ap.add_argument("width", type=float, help="عرض گذر پیشنهادی")
    ap.add_argument("--widening", type=float, default=0, help="مساحت مورد تعریض")
    ap.add_argument("--no-basement", action="store_true")
    ap.add_argument("--no-parking", action="store_true")
    ap.add_argument("--garden-protection", action="store_true")
    ap.add_argument("--heritage", action="store_true")
    ap.add_argument("--worn", type=int, metavar="N", help="بافت فرسوده با N قطعه تجمیعی")
    ap.add_argument("--merged", type=int, metavar="N",
                    help="پلاک حاصل تجمیع N قطعه خارج از بافت فرسوده (بدون تشویق)")
    ap.add_argument("--units", type=int)
    ap.add_argument("--use-3-1-7", action="store_true", help="استفاده از 3-1-7 بدون پرسش")
    ap.add_argument("--reduce-coverage", action="store_true",
                    help="کاهش سطح اشغال برای تأمین فضای باز واحد بیشتر (3-1-5)، بدون پرسش")
    argv = sys.argv[1:]
    if not argv:
        # Started with no arguments (e.g. VS Code "Run Python File"): ask for the required ones.
        print("پهنه‌ها:", " ".join(SUBZONES))
        argv = [input("zone (e.g. R131): ").strip(),
                input("area (مساحت سند, m²): ").strip(),
                input("width (عرض گذر, m): ").strip()]
        argv += input("extra options (optional, e.g. --widening 40): ").split()
    a = ap.parse_args(argv)
    p = Parcel(a.zone, a.area, a.width, a.widening, not a.no_basement, not a.no_parking,
               a.garden_protection, a.heritage, bool(a.worn), a.worn or a.merged or 1, a.units,
               use_3_1_7=a.use_3_1_7, reduce_coverage_for_units=a.reduce_coverage)
    r = compute(p)
    print(report(r))

    def ask(question):
        try:
            return input("\n" + question + " (بله/خیر): ").strip().lower() in ("بله", "آره", "ب", "y", "yes", "1")
        except EOFError:
            return False

    # After the plot's rules are announced, offer 3-1-7 (R1 only) and recompute on "yes".
    if r.status == "ok" and r.floors_if_coverage_reduced and not p.use_3_1_7 and ask(QUESTION_3_1_7):
        p.use_3_1_7 = True
        r = compute(p)
        print("\n— محاسبه مجدد با بند 3-1-7 —\n")
        print(report(r))
    # Fewer units than floors: suggest a duplex top or a lower coverage, and recompute on "yes".
    if (r.status == "ok" and r.units_offer and not p.reduce_coverage_for_units
            and ask(QUESTION_REDUCE_COVERAGE)):
        p.reduce_coverage_for_units = True
        print("\n— محاسبه مجدد با کاهش سطح اشغال (3-1-5) —\n")
        print(report(compute(p)))


if __name__ == "__main__":
    main()
