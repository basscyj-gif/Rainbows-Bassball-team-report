#!/usr/bin/env python3
"""협회 사이트(레인보우스)의 타자/투수 기록을 읽어 data.json으로 저장합니다."""
import datetime, json, os, re, sys, urllib.parse, urllib.request
from bs4 import BeautifulSoup

TEAM = 113
BASE = "https://daedeokgu.dbsa.kr/teamPage/scheduleRecord/"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.json")

BAT = {"타율": "avg", "경기": "g", "타석": "pa", "타수": "ab", "안타": "h", "홈런": "hr",
       "타점": "rbi", "득점": "r", "도루": "sb", "볼넷": "bb", "사구": "hbp", "삼진": "so",
       "2루타": "2b", "3루타": "3b", "OPS": "ops", "출루율": "obp", "장타율": "slg"}
PIT = {"평균자책점": "era", "경기": "g", "승리": "w", "패배": "l", "세이브": "sv", "이닝": "ip",
       "피안타": "h", "피홈런": "hr", "볼넷": "bb", "사구": "hbp", "삼진": "k", "실점": "r", "자책점": "er",
       "이닝당출루율": "whip", "피안타율": "oavg", "홀드": "hld", "선발": "gs"}


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (team lineup tool)"})
    return urllib.request.urlopen(req, timeout=30).read().decode("utf-8")


def head(th):
    lines = [x.strip() for x in th.get_text("\n").split("\n") if x.strip()]
    return lines[0].replace("▼", "").replace("▲", "").strip() if lines else ""


def num(s):
    s = s.split()[0] if s.split() else ""
    try:
        f = float(s)
        return int(f) if f.is_integer() and "." not in s else f
    except ValueError:
        return None


def tables(html):
    out = []
    for t in BeautifulSoup(html, "html.parser").find_all("table"):
        hs = [head(th) for th in t.find_all("th")]
        rows = [[c.get_text(" ", strip=True) for c in tr.find_all("td")]
                for tr in t.find_all("tr") if tr.find("td")]
        out.append((hs, rows))
    return out


def stats(html, mp):
    basic = detail = None
    for hs, rows in tables(html):
        if "선수명" in hs and len(hs) > 2:
            basic = (hs, rows)
        elif "선수명" not in hs and len(hs) > 10:
            detail = (hs, rows)
    if not basic or not basic[1]:
        raise SystemExit("기록 표를 찾지 못했습니다. 사이트 구조가 바뀌었을 수 있습니다.")
    out = {}
    for i, row in enumerate(basic[1]):
        parts = [(basic[0], row)]
        if detail and i < len(detail[1]):
            parts.append((detail[0], detail[1][i]))
        rec = {}
        for hs, r in parts:
            for h, v in zip(hs, r):
                k = mp.get(h.split("(")[0].strip())
                if k:
                    rec[k] = num(v)
        name = re.sub(r"\s*\(.*\)\s*$", "", dict(zip(basic[0], row))["선수명"]).strip()
        out[name] = rec
    return out


SITE = "https://daedeokgu.dbsa.kr/"


def team_name(html):
    t = BeautifulSoup(html, "html.parser").find("title")
    return t.get_text().split()[0] if t and t.get_text().split() else ""


def latest_game(html):
    """경기 목록에서 가장 최근 경기의 (일시, 기록 주소, 상대팀)을 돌려줍니다."""
    best = None
    for tr in BeautifulSoup(html, "html.parser").find_all("tr"):
        a = tr.find("a", href=re.compile(r"getGameRecord\.hs\?.*gameScheduleSeq=\d+"))
        m = re.search(r"\d{4}-\d{2}-\d{2}(?: \d{2}:\d{2})?", tr.get_text(" "))
        if not (a and m):
            continue
        opp = ""
        for t in tr.find_all("a", href=re.compile(r"teamSeq=\d+")):
            if re.search(r"teamSeq=(\d+)", t["href"]).group(1) != str(TEAM):
                opp = t.get_text(strip=True)
        g = (m.group(0), a["href"], opp)
        if best is None or g[0] > best[0]:
            best = g
    return best


def _name(cells):
    for i, c in enumerate(cells):
        m = re.fullmatch(r"(.+?)\s*\(\d+\)", c)
        if m:
            return i, m.group(1).strip()
    return None, None


def game_last(html, team):
    """경기 상세 페이지에서 우리 팀 선수별 기록 문장을 만듭니다."""
    bats, pits, score = {}, {}, None
    for t in BeautifulSoup(html, "html.parser").find_all("table"):
        ths = [head(th) for th in t.find_all("th")]
        rows = [[c.get_text(" ", strip=True) for c in tr.find_all("td")]
                for tr in t.find_all("tr") if tr.find("td")]
        if not ths:
            continue
        if "R" in ths and "1회" in ths:
            ours = opp = None
            for r in rows:
                if r and team in r[0]:
                    ours = r[-4]
                elif r:
                    opp = r[-4]
            if ours and opp:
                score = (ours, opp)
        elif team in ths[0] and "타석" in ths:
            for r in rows:
                i, n = _name(r)
                if n is None or n in bats or len(r) < i + 8:
                    continue
                pa, ab, h, rbi, run, sb = r[-7:-1]
                txt = "%s타석 %s타수 %s안타" % (pa, ab, h)
                for v, lb in ((rbi, "타점"), (run, "득점"), (sb, "도루")):
                    if v not in ("", "0"):
                        txt += " %s%s" % (v, lb)
                bats[n] = txt
        elif team in ths[0] and "등판" in ths:
            for r in rows:
                i, n = _name(r)
                c = r[i + 1:] if n else []
                if n is None or len(c) < 12 or n in pits:
                    continue
                txt = "%s %s이닝 %s피안타 %s사사구 %s삼진 %s실점(%s자책)" % (c[0], c[2], c[6], c[8], c[9], c[10], c[11])
                pits[n] = txt + (" · " + c[1] if c[1] else "")
    res = ""
    if score:
        try:
            a, b = int(score[0]), int(score[1])
            res = "%d:%d %s" % (a, b, "승" if a > b else "패" if a < b else "무")
        except ValueError:
            pass
    return {"result": res, "batters": bats, "pitchers": pits}


def detect_year(html):
    soup = BeautifulSoup(html, "html.parser")
    for o in soup.find_all("option", selected=True):
        m = re.fullmatch(r"\s*(20\d\d)\s*(년)?\s*", o.get_text())
        if m:
            return int(m.group(1))
    text = soup.get_text(" ")
    m = re.search(r"\*\s*(20\d\d)", text) or re.search(r"(20\d\d)년\s+20\d\d", text)
    return int(m.group(1)) if m else None


def main():
    hb = get(BASE + "getBatterRecord.hs?teamSeq=%d" % TEAM)
    hp = get(BASE + "getPitcherRecord.hs?teamSeq=%d" % TEAM)
    new = {"batters": stats(hb, BAT), "pitchers": stats(hp, PIT)}
    kst = datetime.timezone(datetime.timedelta(hours=9))
    now = datetime.datetime.now(kst)
    old = json.load(open(OUT, encoding="utf-8")) if os.path.exists(OUT) else {}
    years = old.get("years", {})
    year = detect_year(hb)
    if year is None:
        year = now.year
        print("연도를 찾지 못해 올해(%d)로 가정합니다" % year)
        prev = years.get(str(year - 1))
        if prev and prev.get("batters") == new["batters"]:
            print("전년 기록 그대로라 건너뜁니다")
            return
    last = old.get("last")
    try:
        lh = get(BASE + "getGameRecord.hs?teamSeq=%d" % TEAM)
        g = latest_game(lh)
        if g:
            r = game_last(get(urllib.parse.urljoin(SITE, g[1])), team_name(lh))
            if r["batters"] or r["pitchers"]:
                r.update(date=g[0][:10], opp=g[2])
                last = r
    except Exception as e:
        print("직전 경기 기록을 읽지 못했습니다:", e)
    if years.get(str(year)) == new and old.get("last") == last:
        print("변경 없음")
        return
    years[str(year)] = new
    out = {"updated": now.strftime("%Y-%m-%d %H:%M"), "years": years}
    if last:
        out["last"] = last
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("저장: %d년, 타자 %d명, 투수 %d명" % (year, len(new["batters"]), len(new["pitchers"])))


if __name__ == "__main__":
    main()
