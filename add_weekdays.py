import json
from pathlib import Path

p = Path("backend/data/relative_date_phrases.json")
data = json.loads(p.read_text(encoding="utf-8-sig"))

new = [
 {"type":"weekday_end","weekday":0,"aliases":["lundi","jusqu'à lundi","letnin","el etnin","litnin","نهار الاثنين","يوم الاثنين","الاثنين","الإثنين"],"fr":"jusqu’à lundi","ar":"حتى يوم الاثنين","derja":"حتى نهار الاثنين"},
 {"type":"weekday_end","weekday":1,"aliases":["mardi","jusqu'à mardi","tletha","ethletha","نهار الثلاثاء","يوم الثلاثاء","الثلاثاء"],"fr":"jusqu’à mardi","ar":"حتى يوم الثلاثاء","derja":"حتى نهار الثلاثاء"},
 {"type":"weekday_end","weekday":2,"aliases":["mercredi","jusqu'à mercredi","larb3a","el arb3a","نهار الأربعاء","يوم الأربعاء","الأربعاء"],"fr":"jusqu’à mercredi","ar":"حتى يوم الأربعاء","derja":"حتى نهار الأربعاء"},
 {"type":"weekday_end","weekday":3,"aliases":["jeudi","jusqu'à jeudi","el khmis","khmis","نهار الخميس","يوم الخميس","الخميس"],"fr":"jusqu’à jeudi","ar":"حتى يوم الخميس","derja":"حتى نهار الخميس"},
 {"type":"weekday_end","weekday":4,"aliases":["vendredi","jusqu'à vendredi","nhar el jom3a","nhar jom3a","نهار الجمعة","يوم الجمعة"],"ambiguous_aliases":["jom3a","jem3a","il jom3a","el jom3a","الجمعة","جمعة"],"fr":"jusqu’à vendredi","ar":"حتى يوم الجمعة","derja":"حتى نهار الجمعة"},
 {"type":"weekday_end","weekday":5,"aliases":["samedi","jusqu'à samedi","sebt","essebt","نهار السبت","يوم السبت","السبت"],"fr":"jusqu’à samedi","ar":"حتى يوم السبت","derja":"حتى نهار السبت"},
]

existing = {(e.get("type"), e.get("weekday")) for e in data}
added = 0
for e in new:
    if (e["type"], e["weekday"]) not in existing:
        data.append(e)
        added += 1

p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"entries now: {len(data)} (added {added})")