"""日本のゴルフ場一覧（courses.json）を OpenStreetMap から作る。GitHub Actions で実行。"""
import json, re, time, urllib.request, urllib.parse, concurrent.futures as cf

OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
UA = {"User-Agent": "shotlog-course-list/1.0 (GitHub Actions)"}

def overpass(q):
    for attempt in range(4):
        for url in OVERPASS:
            try:
                req = urllib.request.Request(url, data=urllib.parse.urlencode({"data": q}).encode(), headers=UA)
                with urllib.request.urlopen(req, timeout=400) as r:
                    return json.load(r)["elements"]
            except Exception as e:
                print("overpass error", url, e); time.sleep(20)
    raise SystemExit("overpass failed")

AREA = 'area["ISO3166-1"="JP"][admin_level=2]->.jp;'
courses = overpass(f'[out:json][timeout:600];{AREA}(way["leisure"="golf_course"](area.jp);relation["leisure"="golf_course"](area.jp););out tags bb;')
holes = overpass(f'[out:json][timeout:600];{AREA}way["golf"="hole"](area.jp);out tags geom;')
for h in holes:
    g = h.get("geometry") or []
    if g: h["center"] = {"lat": sum(p["lat"] for p in g) / len(g), "lon": sum(p["lon"] for p in g) / len(g)}
print("courses", len(courses), "holes", len(holes))

# 市区町村名（国土地理院の逆ジオコーダ＋市区町村コード表）
muni = {}
try:
    txt = urllib.request.urlopen(urllib.request.Request("https://maps.gsi.go.jp/js/muni.js", headers=UA), timeout=60).read().decode("utf-8")
    for m in re.finditer(r'MUNI_ARRAY\["(\d+)"\]\s*=\s*\'([^\']*)\'', txt):
        p = m.group(2).split(",")
        if len(p) >= 4: muni[m.group(1).lstrip("0")] = (p[1], p[3].replace("　", ""))
except Exception as e:
    print("muni error", e)

def area_of(lat, lon):
    try:
        u = f"https://mreversegeocoder.gsi.go.jp/reverse-geocoder/LonLatToAddress?lat={lat}&lon={lon}"
        d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=20))
        code = d["results"]["muniCd"].lstrip("0")
        pref, city = muni.get(code, ("", ""))
        return (pref + " " + city).strip()
    except Exception:
        return ""

out, seen, hole_map = [], set(), {}
for e in courses:
    t = e.get("tags", {}); b = e.get("bounds")
    name = t.get("name:ja") or t.get("name") or t.get("official_name")
    if not name or not b: continue
    alt = " ".join(x for x in {t.get("name"), t.get("name:ja-Hira"), t.get("name:ja-Kana"), t.get("name:en"), t.get("alt_name"), t.get("official_name"), t.get("short_name")} if x and x != name)
    lat = round((b["minlat"] + b["maxlat"]) / 2, 5); lon = round((b["minlon"] + b["maxlon"]) / 2, 5)
    key = (name, round(lat, 2), round(lon, 2))
    if key in seen: continue
    seen.add(key)
    inside = [h for h in holes if "center" in h and b["minlat"] - .002 <= h["center"]["lat"] <= b["maxlat"] + .002 and b["minlon"] - .002 <= h["center"]["lon"] <= b["maxlon"] + .002 and len(h.get("geometry") or []) >= 2]
    n = len(inside)
    if inside:
        def par(t):
            try: return int(str(t.get("par", "")).strip())
            except ValueError: return None
        hole_map[f"{name}|{lat},{lon}"] = [{"r": str(h.get("tags", {}).get("ref", "")).strip(), "p": par(h.get("tags", {})),
            "l": [[round(p["lat"], 6), round(p["lon"], 6)] for p in h["geometry"]]} for h in inside]
    out.append({"n": name, "a": alt, "c": [lat, lon], "b": [round(b["minlat"], 5), round(b["minlon"], 5), round(b["maxlat"], 5), round(b["maxlon"], 5)], "h": n, "p": ""})

with cf.ThreadPoolExecutor(4) as ex:
    for c, a in zip(out, ex.map(lambda c: area_of(*c["c"]), out)):
        c["p"] = a

out.sort(key=lambda c: c["n"])
with open("courses.json", "w", encoding="utf-8") as f:
    f.write("[\n" + ",\n".join(json.dumps(c, ensure_ascii=False, separators=(",", ":")) for c in out) + "\n]\n")
with open("holes.json", "w", encoding="utf-8") as f:
    json.dump(hole_map, f, ensure_ascii=False, separators=(",", ":"))
print("wrote", len(out), "courses;", sum(1 for c in out if c["h"]), "with hole data")
