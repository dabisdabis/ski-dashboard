import glob
import json
import os
import random
import re
import time
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = {"User-Agent": "Mozilla/5.0 (compatible; ski-dashboard/1.0)"}

REGIONS = {
    "1": ("skiwelt-wilder-kaiser-brixental", [239]),
    "2": ("ski-juwel-alpbachtal-wildschoenau", [3123]),
    "3": ("zillertal-arena", [258]),
    "4": ("kitzski", [197]),
    "5": ("3-laender-freizeit-arena", [1475]),
    "6a": ("skicircus-saalbach-hinterglemm-leogang", [3996]),
    "6b": ("zell-am-see-schmittenhoehe", [612]),
    "6c": ("kaprun-kitzsteinhorn-maiskogel", []),
    "7": ("wildkogel-arena", [1474]),
    "8": ("naglkoepf-piesendorf", [864]),
    "9": ("weisssee-gletscherwelt-uttendorf", [250]),
    "10": ("rauris", [3963]),
    "11a": ("moelltaler-gletscherbahnen", [210]),
    "11b": ("bergbahnen-ankogel-mallnitz", [209]),
    "12": ("lungau", []),
    "13": ("bergbahn-obertauern", [217]),
    "14a": ("snow-space-salzburg-zauchensee-shuttleberg", [3259, 256, 1436]),
    "14b": ("gastein", [3152, 1375]),
    "14c": ("grossarltal", [1376]),
    "14d": ("super-ski-area-5", [4160]),
    "14e": ("schladming-dachstein", [3288]),
    "15": ("werfenweng", [540]),
    "16": ("dachstein-west", [3336, 218, 1425]),
    "17": ("abtenau", [584]),
    "18": ("postalm-winterpark", [4271]),
    "19": ("zinkenlifts", [433]),
    "20": ("untersbergbahn-1", []),
    "21": ("super-ski-area-7", []),
    "22": ("hinterstoder-wurzeralm", [469, 184]),
    "23": ("hochficht", []),
}

OFF = {
    "16": "https://www.dachstein-salzkammergut.com/en",
    "20": "https://www.untersbergbahn.at",
    "23": "https://skisport.com/hochficht",
}

MAP_OVERRIDES = {
    "16": "https://winter.intermaps.com/dachstein_west",
    "21": "https://winter.intermaps.com/kreischberg",
    "22": "https://winter.intermaps.com/hinterstoder",
}

EXCLUDE_LINKS = r"facebook|instagram|youtube|tiktok|bruendl|superskicard|#25|schema\.org|w3\.org"
EXCLUDE_SITES = r"skiamade|alpincard|bruendl"


def fetch(url: str, retries: int = 3) -> str:
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=45) as resp:
                return resp.read().decode("utf-8", "ignore")
        except Exception as exc:
            if attempt == retries - 1:
                raise
            print(f"retry {url}: {exc}", flush=True)
            time.sleep(2 * (attempt + 1))
    return ""


def num(text: str) -> int:
    return int(re.sub(r"[^\d]", "", text or "") or 0)


def parse_ssc_page(slug: str) -> dict:
    html_raw = fetch(f"https://www.superskicard.com/en/{slug}.html")
    hu = html_raw.replace('\\"', '"')
    kf = re.findall(
        r'_value">([^<]*)</p><p class="[^"]*_label">([^<]*)</p><p class="[^"]*_subLabel">([^<]*)',
        html_raw,
    )
    snow = None
    lo = ls = None
    for v, label, sub in kf:
        if label.startswith("Snow depth mountain"):
            snow = num(v)
        elif label == "Lifts":
            lo = re.sub(r"\D", "", sub)
        elif label == "Slopes":
            ls = re.sub(r"\D", "", sub)

    items = {}
    for m in re.finditer(r'\{"disableAggregation".*?"typename":"[^"]*"\}', hu):
        obj = m.group(0)
        g = lambda k: (re.search(r'"%s":("?)([^",}]*)' % k, obj) or [None, None, None])[2]
        key = (g("id"), g("title"), g("type"))
        items[key] = dict(
            len=int(g("length") or 0),
            status=int(g("status") or 0),
            type=g("type") or "",
            title=g("title") or "",
        )

    agg = defaultdict(lambda: dict(n=0, km=0.0, nopen=0, kmopen=0.0))
    for it in items.values():
        t = it["type"]
        if t.startswith(("easy-piste", "medium-piste", "difficult-piste")):
            a = agg[t[:4]]
            a["n"] += 1
            a["km"] += it["len"] / 1000.0
            if it["status"] == 1:
                a["nopen"] += 1
                a["kmopen"] += it["len"] / 1000.0

    hrefs = [
        u
        for u in dict.fromkeys(re.findall(r'href="(https?://[^"]*)"', html_raw))
        if not re.search(EXCLUDE_LINKS, u)
    ]
    maps = [
        u
        for u in dict.fromkeys(re.findall(r'"url":"(https?://[^"]*)"', hu))
        if not re.search(EXCLUDE_LINKS, u)
    ]
    return dict(
        snow=snow,
        lifts_open_txt=lo,
        slopes_open_txt=ls,
        pistes={k: {x: round(y, 1) for x, y in v.items()} for k, v in agg.items()},
        site=hrefs,
        maps=maps,
    )


def fetch_snowcz_reports() -> dict:
    html_raw = fetch("https://snow.cz/snih-stav-snehu/zeme/1-rakousko/0/order/name/perpage/65536")
    rows = re.findall(r"<tr class='row\d'>(.*?)</tr>", html_raw, re.S)
    rep = {}
    for r in rows:
        m = re.search(r"href='/snih-stav-snehu/detail/([^']*)' title='([^']*)'", r)
        sn = re.search(
            r'<td class="short">([^<]*)</td>\s*<td class="short">([^<]*)</td>\s*<td class="short open-bar">\s*([^<]*)',
            r,
        )
        if m and sn:
            rep[m.group(1)] = (m.group(2), sn.groups())
    return rep


def repsum(rep: dict, ids: list[int]) -> dict:
    sn = lo = lt = ko = kt = 0
    miss = []
    for i in ids:
        matches = [v for k, v in rep.items() if k.split("-")[0] == str(i)]
        if not matches:
            miss.append(i)
            continue
        s = matches[0][1]
        sn = max(sn, num(s[0]))
        a = re.findall(r"\d+", s[1])
        b = re.findall(r"\d+", s[2])
        if len(a) >= 2:
            lo += int(a[0])
            lt += int(a[1])
        if len(b) >= 2:
            ko += int(b[0])
            kt += int(b[1])
    return dict(snow=sn, lo=lo, lt=lt, ko=ko, kt=kt, ok=bool(ids) and not miss)


def main() -> None:
    base_list = json.load(open(os.path.join(ROOT, "data", "static_resorts.json"), encoding="utf-8"))
    base = {d["no"]: d for d in base_list}

    print("Fetching snow.cz snow report...", flush=True)
    rep = fetch_snowcz_reports()

    slugs = [slug for slug, _ in REGIONS.values()]
    ssc = {}

    def worker(slug: str) -> None:
        ssc[slug] = parse_ssc_page(slug)
        print(f"parsed SSC: {slug}", flush=True)

    with ThreadPoolExecutor(max_workers=4) as ex:
        list(ex.map(worker, slugs))

    out = []
    for no, (slug, rids) in REGIONS.items():
        d = dict(base[no])
        s = ssc[slug]
        r_sum = repsum(rep, rids)
        pistes = s["pistes"]
        cnt = [int(pistes.get(k, {}).get("n", 0)) for k in ("easy", "medi", "diff")]
        d["cnt"] = cnt if sum(cnt) > 0 else None
        d["snow"] = max(r_sum["snow"], s["snow"] or 0)

        kmo = sum(v["kmopen"] for v in pistes.values())
        so = num(s["slopes_open_txt"] or "0")
        if r_sum["ok"] and r_sum["ko"] == 0 and so > 0 and kmo > 0:
            d["open_km"] = round(kmo)
            d["open_total"] = r_sum["kt"]
            d["open_src"] = "SSC (odhad)"
        elif r_sum["ok"]:
            d["open_km"] = r_sum["ko"]
            d["open_total"] = r_sum["kt"]
            d["open_src"] = "snow.cz"
        else:
            if so == 0:
                d["open_km"] = 0
                d["open_total"] = d.get("total")
                d["open_src"] = "SSC"
            elif kmo > 0:
                d["open_km"] = round(kmo)
                d["open_total"] = d.get("total")
                d["open_src"] = "SSC (odhad)"
            else:
                d["open_km"] = None
                d["open_total"] = d.get("total")
                d["open_src"] = ""

        d["slopes_open"] = so
        d["lifts_open"] = r_sum["lo"] if r_sum["ok"] else num(s["lifts_open_txt"] or "0")
        d["lifts_total"] = r_sum["lt"] if r_sum["ok"] else None

        sites = [u for u in s["site"] if not re.search(EXCLUDE_SITES, u)]
        d["site"] = OFF.get(no) or (sites[0] if sites else (s["site"][0] if s["site"] else d.get("site")))

        mp = MAP_OVERRIDES.get(no) or (
            s["maps"][0].replace("\\\\u0026", "&").replace("\\u0026", "&") if s["maps"] else None
        )
        d["map_kind"] = "interaktivní" if mp else "statická"
        if not mp:
            mp = (
                f"https://snow.cz/stredisko/{d['ids'][0]}/mapa"
                if d.get("ids")
                else f"https://www.superskicard.com/en/{slug}.html"
            )
        d["map"] = mp
        d["ssc"] = f"https://www.superskicard.com/en/{slug}.html"
        out.append(d)

    img_files = sorted(
        os.path.basename(p)
        for p in glob.glob(os.path.join(ROOT, "images", "*.*"))
        if p.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))
    )
    bg_rel = f"images/{random.choice(img_files)}" if img_files else ""

    now_prg = datetime.now(ZoneInfo("Europe/Prague")).strftime("%-d. %-m. %Y %H:%M")
    with open(os.path.join(ROOT, "data", "resorts.json"), "w", encoding="utf-8") as f:
        json.dump({"updated": now_prg, "bg": bg_rel, "resorts": out}, f, ensure_ascii=False, indent=2)

    tpl = open(os.path.join(ROOT, "scripts", "template.html"), encoding="utf-8").read()
    rendered = (
        tpl.replace("__DATA__", json.dumps(out, ensure_ascii=False))
        .replace("__DATE__", now_prg)
        .replace("__BG__", bg_rel)
    )
    with open(os.path.join(ROOT, "index.html"), "w", encoding="utf-8") as f:
        f.write(rendered)
    print(f"Updated index.html at {now_prg} ({len(out)} resorts, bg={bg_rel})", flush=True)


if __name__ == "__main__":
    main()
