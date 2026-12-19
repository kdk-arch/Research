"""Worked examples; run: python3 -m pytest -q  (or python3 test_density.py)"""
import re

from density import SUBZONES, QUESTION_REDUCE_COVERAGE, context_text, MSG_EXPERT_CHECK, MSG_AREA_BELOW_70, MSG_UNITS_BELOW_FLOORS, PARKING_CONDITION, MSG_WIDENING_SHORTFALL, MSG_STREET_BELOW_6, Parcel, compute, counted_area, garden_residential, storage_limit


def test_full_lot_table17():
    r = compute(Parcel("R131", 400, 12))
    assert (r.far_pct, r.floors, r.coverage_pct) == (260, 5, 55)
    assert r.far_area == 1040 and r.coverage_area == 220
    assert r.max_height == 21.60


def test_table17_thresholds_checked_first():
    r = compute(Parcel("R131", 400, 12))          # S >= 350 and w >= 12: TBL-17 applies directly
    assert r.applied_rule == "TBL-17 R131"


def test_short_street_falls_back_to_table18():
    r = compute(Parcel("R131", 400, 10))          # area meets TBL-17, street 10 < 12 -> TBL-18
    assert r.applied_rule.startswith("TBL-18") and (r.far_pct, r.floors) == (220, 4)


def test_small_lot_table18():
    r = compute(Parcel("R132", 200, 16))          # 180 <= S < 250
    assert (r.far_pct, r.floors, r.coverage_pct) == (150, 3, 50)


def test_narrow_street_drops_row():
    r = compute(Parcel("R122", 320, 8))           # area allows 240% but needs 10 m
    assert (r.far_pct, r.floors) == (180, 3)


def test_r111_tiny_lot_out_of_table():
    assert compute(Parcel("R111", 60, 6)).status == "not_covered"


def test_street_below_6m():
    r = compute(Parcel("R121", 300, 5))
    assert r.status == "not_covered" and r.messages == [MSG_STREET_BELOW_6]


def test_narrow_street_without_table18_a3():
    r = compute(Parcel("R241", 900, 20))          # R241 needs 24 m; no TBL-18 rows -> A3 with TBL-16
    assert (r.floors, r.far_pct) == (8, 280)      # 8 floors x 35% coverage


def test_area_below_70_message():
    r = compute(Parcel("R131", 60, 12))
    assert r.status == "not_covered" and MSG_AREA_BELOW_70 in r.messages


def test_widening_under_10pct():
    r = compute(Parcel("R121", 300, 8, widening_area=20))
    assert r.area_coverage_base == 300 and r.far_area == 540


def test_widening_exactly_10pct_is_case_a():
    r = compute(Parcel("R121", 300, 8, widening_area=30))   # exactly 10%
    assert r.area_coverage_base == 300 and r.far_area == 540 and not r.flags


def test_widening_over_10pct():
    r = compute(Parcel("R131", 300, 10, widening_area=40))
    assert r.area_density_base == 300 and r.area_coverage_base == 260
    assert r.far_area == 660                      # 220% of deed
    assert r.coverage_area == 143                 # 55% of remainder
    assert r.floors == 5                          # 4 from TBL-18 row + 1 for widening (2-9-24 ب)
    assert r.far_area_realizable == 660
    assert MSG_WIDENING_SHORTFALL not in r.messages  # 5 x 143 = 715 >= 660


def test_3_1_7_adds_floor_and_reduces_coverage():
    base = compute(Parcel("R131", 400, 12))                    # 260% = 1040, 5 floors, 220 m² coverage
    assert base.floors_if_coverage_reduced == 6
    r = compute(Parcel("R131", 400, 12, use_3_1_7=True))
    assert r.floors == 6 and r.coverage_area == 173.33         # 1040 / 6
    assert r.far_area == 1040 and r.far_area_realizable <= 1040
    assert r.open_area > base.open_area
    assert r.basement_coverage_area == base.basement_coverage_area


def test_3_1_7_not_for_r2():
    r = compute(Parcel("R221", 300, 10, use_3_1_7=True))
    assert r.floors == 4 and r.floors_if_coverage_reduced is None


def test_widening_row_uses_deed_area():
    # P1: deed 360 meets R131's 350 m² threshold even though the remainder is 320
    r = compute(Parcel("R131", 360, 12, widening_area=40))
    assert r.applied_rule == "TBL-17 R131" and r.far_pct == 260
    assert r.far_area == 936 and r.coverage_area == 176   # 260% of deed, 55% of remainder
    assert r.floors == 6                                  # 5 + 1 (2-9-24 ب): 5 x 176 = 880 < 936


def test_widening_top_floor_and_units_offer():
    r = compute(Parcel("R221", 275, 10, widening_area=35))   # 12.7% widening
    assert (r.far_area, r.coverage_area, r.floors) == (550, 132, 5)
    assert r.top_floor_area == 22                              # 550 - 4 x 132
    assert r.max_units == 4 and r.units_offer == (5, 115)      # 240 - 5 x 25 = 115; 5 x 115 >= 550
    assert MSG_UNITS_BELOW_FLOORS + " دو طبقه آخر بصورت دوبلکس طراحی گردد." in r.messages
    assert any(m.startswith(PARKING_CONDITION) and "550" not in m for m in r.messages)   # no FAR change


def test_two_duplexes_and_parking_condition_with_loss():
    r = compute(Parcel("R131", 300, 10, widening_area=150))    # 5 floors, 3 units
    assert MSG_UNITS_BELOW_FLOORS + " چهار طبقه آخر بصورت دو واحد دوبلکس طراحی گردد." in r.messages
    assert any(m.startswith(PARKING_CONDITION + " (4 واحد پارکینگ)") and "از 412.5 به 350" in m for m in r.messages)


def test_reduce_coverage_for_units():
    r = compute(Parcel("R221", 275, 10, widening_area=35, reduce_coverage_for_units=True))
    assert (r.coverage_area, r.max_units, r.floors) == (115, 5, 5)
    assert r.top_floor_area == 90 and r.far_area_realizable == 550


def test_widening_shortfall_message():
    r = compute(Parcel("R131", 300, 10, widening_area=150))   # 50% widening
    assert r.coverage_area == 82.5 and r.floors == 5              # 55% of 150; 4 + 1
    assert r.far_area == 660 and r.far_area_realizable == 412.5   # 5 x 82.5 < 660
    assert MSG_WIDENING_SHORTFALL in r.messages


def test_incentive_one_class():
    r = compute(Parcel("R121", 900, 10))          # 3x min subdivision 300
    assert r.applied_rule.endswith("R122") and r.far_pct == 240


def test_incentive_limited_by_street():
    r = compute(Parcel("R121", 1500, 10))         # 5x, but R131 needs 12 m
    assert r.applied_rule.endswith("R122")


def test_incentive_top_class_extra_floor():
    r = compute(Parcel("R132", 1500, 20))         # 3x of 500 -> one incentive floor on top of 6
    assert r.floors == 7 and r.far_pct == 330


def test_height_for_unlisted_floor_count():
    # A4: 7 floors is not in TBL-17 -> nearest listed is 6 floors (23.80) + 1 x 3.2 = 27.00
    r = compute(Parcel("R132", 1500, 20))
    assert r.floors == 7 and r.max_height == 27.0


def test_height_from_any_zone_with_same_floors():
    # A4: 8 floors (R241 on a 20 m street, via A3). R252's 30.10 is a plan miscalculation, so it is
    # not used; nearest correct listing is 9 floors (R241, 33.40) - 3.2 = 30.20
    assert compute(Parcel("R241", 900, 20)).max_height == 30.2


def test_height_own_approved_value_kept():
    # R131 at its own 5 floors keeps the approved 21.60 (rule would give 20.60) ...
    assert compute(Parcel("R131", 400, 12)).max_height == 21.6
    # ... but R221 raised to 5 floors uses the rule: 17.40 + 3.2 = 20.60
    assert compute(Parcel("R221", 275, 10, widening_area=35)).max_height == 20.6


def test_garden_protection_blocks_incentive():
    r = compute(Parcel("R121", 900, 10, in_garden_protection=True))
    assert r.far_pct == 180


def test_over_one_hectare():
    assert compute(Parcel("R122", 12000, 40)).status == "special_plan"


def test_status_quo():
    assert compute(Parcel("R211", 300, 8)).status == "status_quo"


def test_worn_fabric_bonus():
    r = compute(Parcel("R121", 260, 8, in_worn_fabric=True, merged_parcels=4))
    assert r.far_pct == 200                       # 180 + 2×10


def test_merged_lot_gets_no_large_lot_incentive():
    # P7: 2-11-12 is for not subdividing; a merged lot gets only 2-11-13 (180 + 2 x 10)
    r = compute(Parcel("R121", 900, 10, in_worn_fabric=True, merged_parcels=4))
    assert r.applied_rule == "TBL-17 R121" and r.far_pct == 200


def test_merged_outside_worn_fabric_gets_no_incentive():
    # Merged lot outside worn fabric: no 2-11-12 (merged) and no 2-11-13 (not worn fabric)
    r = compute(Parcel("R121", 900, 10, merged_parcels=3))
    assert r.applied_rule == "TBL-17 R121" and r.far_pct == 180


def test_basement_coverage_plus_10_points():
    r = compute(Parcel("R121", 300, 8))           # 60% + 10 = 70% of 300
    assert r.basement_coverage_area == 210


def test_open_space_silent_case_takes_smaller_value():
    # A6: 3-floor TBL-18 row of R132 -> min(R132's 20, 3-floor zone's 25) = 20; 100 / 20 = 5 units
    r = compute(Parcel("R132", 200, 16))
    assert r.open_per_unit == 20 and r.max_units == 5


def test_units_by_open_space():
    r = compute(Parcel("R131", 400, 12))          # open = 400-220 = 180 / 20 = 9 units
    assert r.max_units == 9


def test_no_basement_height():
    assert compute(Parcel("R131", 400, 12, has_basement=False)).max_height == 20.10


def test_garden_residential():
    assert garden_residential(3500).far_pct == 30
    assert garden_residential(1200).status == "not_covered"


def test_counted_area():
    spaces = [{"kind": "residential", "area": 100}, {"kind": "balcony_1side_closed", "area": 10},
              {"kind": "patio", "area": 30}, {"kind": "light_well", "area": 8}]
    total, _ = counted_area(spaces, 300, 165)
    assert total == 113
    assert storage_limit(150) == 12


def test_r131_300_widening_150_fixes():
    # The three fixes of 19 Dec 2026, on the run that found them
    r = compute(Parcel("R131", 300, 10, widening_area=150))
    texts = [t for _, t in r.trace]
    # 1. remainder 660 - 4 x 82.5 = 330 is more than a floor: the top floor is a full 82.5
    assert r.top_floor_area == 82.5
    assert any("= 330 مترمربع" in t and "طبقه آخر هم کامل" in t for t in texts)
    # 2. one A6 candidate: no "از میان"
    assert not any("از میان" in t for t in texts) and any("20 مترمربع ملاک است" in t for t in texts)
    # 3. 660 / 6 = 110 > 82.5: 3-1-7 would not lower coverage, so it is not offered
    assert r.floors_if_coverage_reduced is None and r.floors == 5
    assert r.messages[-1] == MSG_EXPERT_CHECK


def test_3_1_7_not_applied_when_it_does_not_lower_coverage():
    r = compute(Parcel("R131", 300, 10, widening_area=150, use_3_1_7=True))
    assert r.floors == 5 and r.coverage_area == 82.5 and r.far_area_realizable == 412.5


def test_expert_check_when_a_question_follows():
    r = compute(Parcel("R131", 400, 12))          # 3-1-7 is offered
    assert r.floors_if_coverage_reduced == 6 and r.messages[-1] == MSG_EXPERT_CHECK
    r = compute(Parcel("R221", 300, 10))          # no question, no fix
    assert MSG_EXPERT_CHECK not in r.messages


def _text(*args, **kw):
    p = Parcel(*args, **kw)
    return context_text(p, compute(p))


def test_context_text_has_no_internal_codes():
    bad = re.compile(r"TBL-|\bA\d\b|\bP\d\b|OI-|m²|\d%")
    for zone in SUBZONES:
        if zone == "R255":          # no floor limit: the engine does not compute it (known gap)
            continue
        for area, width, widening in ((150, 10, 0), (300, 12, 40), (965, 12, 0), (60, 5, 0)):
            t = _text(zone, area, width, widening_area=widening)
            assert not bad.search(t), (zone, area, bad.search(t).group())


def test_context_text_labels():
    t = _text("R221", 230, 10, widening_area=30)
    assert "سطح اشغال (بر اساس مساحت باقیمانده): 55٪ = 110 مترمربع" in t
    assert "زیربنای طبقه آخر: 19.0٪ = 38 مترمربع" in t
    assert "دو طبقه آخر بصورت دوبلکس" in t
    assert QUESTION_REDUCE_COVERAGE in t and MSG_EXPERT_CHECK in t
    assert "اگر متقاضی سطح اشغال را کم کند: تراکم 160٪ = 368" in t


def test_context_text_alternative_3_1_7():
    t = _text("R131", 300, 12, widening_area=40)
    assert "اگر متقاضی از بند 3-1-7 استفاده کند:" in t
    assert "6 طبقه، ارتفاع 23.80 متر" in t


def test_context_text_no_3_1_7_when_it_does_not_lower_coverage():
    t = _text("R131", 300, 10, widening_area=150)
    assert "آیا مایل به استفاده از شرایط بند 3-1-7" not in t and "از بند 3-1-7 استفاده کند" not in t


def test_context_text_stop():
    t = _text("R121", 300, 5)
    assert "ضابطه: محاسبه نمی‌شود." in t and MSG_STREET_BELOW_6 in t


def test_q_demo_copy_is_current():
    # q_demo runs its own copy (Q_demo/src/q_demo/density.py); after a change here, copy it again
    from pathlib import Path
    here = Path(__file__).resolve().parent
    copy = here / "Q_demo" / "src" / "q_demo" / "density.py"
    if copy.exists():
        assert copy.read_bytes() == (here / "density.py").read_bytes(), "cp density.py Q_demo/src/q_demo/"


if __name__ == "__main__":
    import sys
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn(); print("ok  ", name)
            except AssertionError as e:
                fails += 1; print("FAIL", name, e)
    sys.exit(fails)
