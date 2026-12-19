"""Build density_qa.jsonl (chat format: one user/assistant pair per line) from density_qa.md."""
import json
import re
import sys
from pathlib import Path

SYSTEM = ("شما کارشناس ضوابط شهرسازی طرح تفصیلی شیراز هستید. ضابطه پلاک مسکونی را گام‌به‌گام و با ذکر بند "
          "محاسبه کنید و پاسخ را با بخش‌های «داده‌ها»، «مراحل محاسبه»، «ضابطه» و در صورت لزوم «پیام» و "
          "«پرسش از متقاضی» بنویسید.")

here = Path(__file__).parent
text = (here / "density_qa.md").read_text(encoding="utf-8")
items = re.split(r"^## سؤال \d+\s*$", text, flags=re.M)[1:]
out = []
for i, block in enumerate(items, 1):
    m = re.search(r"\*\*سؤال:\*\*\s*(.+?)\s*\*\*پاسخ:\*\*\s*(.+?)\s*(?:^---\s*$|\Z)", block, flags=re.S | re.M)
    if not m:
        sys.exit(f"item {i}: cannot find question/answer")
    q, a = m.group(1).strip(), m.group(2).strip()
    out.append({"messages": [{"role": "system", "content": SYSTEM},
                             {"role": "user", "content": q},
                             {"role": "assistant", "content": a}]})
with open(here / "density_qa.jsonl", "w", encoding="utf-8") as f:
    for row in out:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
print(len(out), "items")
