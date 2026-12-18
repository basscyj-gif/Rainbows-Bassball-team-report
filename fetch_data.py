#!/usr/bin/env python3
"""협회 사이트(레인보우스)의 타자/투수 기록을 읽어 data.json으로 저장합니다."""
import datetime, json, os, re, sys, time, urllib.parse, urllib.request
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


LOG = []


def log(*a):
    m = " ".join(str(x) for x in a)
    print(m)
    LOG.append(m)


SITE = "https://daedeokgu.dbsa.kr/"
TEAM_NAME = "레인보우스"
LIST_PAGES = [BASE + "getGameRecord.hs?teamSeq=%d" % TEAM,
              BASE + "getGameSchedule.hs?teamSeq=%d" % TEAM,
              SITE + "m/teamPage/scheduleRecord/getGameRecord.hs?teamSeq=%d" % TEAM,
              SITE + "teamPage/main/getMain.hs?teamSeq=%d" % TEAM]


def team_name(html):
    t = BeautifulSoup(html, "html.parser").find("title")
    w = t.get_text().split() if t else []
    return w[0] if w else TEAM_NAME


def candidates(html):
    """페이지 안의 경기기록 링크에서 (경기번호, 리그구분) 목록을 최신 번호순으로 돌려줍니다."""
    found = {}
    for m in re.finditer(r"getGameRecord\.hs\?([^\"'\s<>]*)", html):
        q = urllib.parse.parse_qs(m.group(1).replace("&amp;", "&"))
        seq = q.get("gameScheduleSeq", [""])[0]
        if seq.isdigit():
            found[int(seq)] = q.get("leagueCategory", ["NORMAL"])[0]
    return sorted(found.items(), reverse=True)


def _name(cells):
    for i, c in enumerate(cells):
        m = re.fullmatch(r"(.+?)\s*\(\d+\)", c)
        if m:
            return i, m.group(1).strip()
    return None, None


def _rows(t):
    return [[c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])] for tr in t.find_all("tr")]


def _find(rows, key):
    for k, r in enumerate(rows):
        if key in r:
            return k
    return None


def game_last(html, team):
    """경기 상세 페이지에서 우리 팀 선수별 기록 문장과 날짜, 상대팀, 결과를 만듭니다."""
    soup = BeautifulSoup(html, "html.parser")
    bats, pits, score, opp_name = {}, {}, None, ""
    for t in soup.find_all("table"):
        rows = _rows(t)
        k = _find(rows, "1회")
        if k is not None and "R" in rows[k]:
            ours = opp = None
            for r in rows[k + 1:]:
                if len(r) < 5:
                    continue
                if team in r[0]:
                    ours = r[-4]
                else:
                    opp, opp_name = r[-4], r[0]
            if ours and opp:
                score = (ours, opp)
            continue
        k = _find(rows, "타석")
        if k is not None and team in rows[k][0]:
            for r in rows[k + 1:]:
                i, n = _name(r)
                if n is None or n in bats or len(r) < i + 8:
                    continue
                pa, ab, h, rbi, run, sb = r[-7:-1]
                txt = "%s타석 %s타수 %s안타" % (pa, ab, h)
                for v, lb in ((rbi, "타점"), (run, "득점"), (sb, "도루")):
                    if v not in ("", "0"):
                        txt += " %s%s" % (v, lb)
                bats[n] = txt
            continue
        k = _find(rows, "등판")
        if k is not None and team in rows[k][0]:
            for r in rows[k + 1:]:
                i, n = _name(r)
                c = r[i + 1:] if n else []
                if n is None or len(c) < 12 or n in pits:
                    continue
                txt = "%s %s이닝 %s피안타 %s사사구 %s삼진 %s실점(%s자책)" % (c[0], c[2], c[6], c[8], c[9], c[10], c[11])
                pits[n] = txt + (" · " + c[1] if c[1] else "")
    res = ""
    if score:
        try:
            a_, b_ = int(score[0]), int(score[1])
            res = "%d:%d %s" % (a_, b_, "승" if a_ > b_ else "패" if a_ < b_ else "무")
        except ValueError:
            pass
    d = re.search(r"(\d{1,2})\.(\d{1,2})\s*\(", soup.get_text(" "))
    return {"result": res, "opp": opp_name, "batters": bats, "pitchers": pits,
            "md": (int(d.group(1)), int(d.group(2))) if d else None}


def to_date(md, now):
    y = now.year - (1 if md > (now.month, now.day) else 0)
    return "%04d-%02d-%02d" % (y, md[0], md[1])


def find_last(now):
    found, tn = [], TEAM_NAME
    for url in LIST_PAGES:
        name = url.split("/")[-1].split("?")[0]
        try:
            html = get(url)
        except Exception as e:
            log("[직전 경기] 목록 열기 실패:", name, e)
            continue
        c = candidates(html)
        log("[직전 경기] %s: 경기 링크 %d개 (글자수 %d)" % (name, len(c), len(html)))
        if c:
            found, tn = c, team_name(html)
            break
    best = None
    for k, (seq, lc) in enumerate(found[:6]):
        time.sleep(1)
        gh = get("%sschedule/getGameRecord.hs?leagueCategory=%s&gameScheduleSeq=%d" % (SITE, lc, seq))
        r = game_last(gh, tn)
        log("[직전 경기] 경기 %d: 팀명=%r 타자 %d명 투수 %d명 날짜=%s" % (seq, tn, len(r["batters"]), len(r["pitchers"]), r["md"]))
        if not (r["batters"] or r["pitchers"]):
            if k == 0:
                log("[직전 경기] 상세 페이지 표 머리글:",
                      [(_rows(t) or [[]])[0][:4] for t in BeautifulSoup(gh, "html.parser").find_all("table")])
            continue
        if r["md"]:
            r["date"] = to_date(r.pop("md"), now)
            if best is None or r["date"] > best["date"]:
                best = r
    if not best and found:
        log("[직전 경기] 읽을 수 있는 경기 기록이 없습니다")
    return best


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
    log("[버전] v5")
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
        log("연도를 찾지 못해 올해(%d)로 가정합니다" % year)
        prev = years.get(str(year - 1))
        if prev and prev.get("batters") == new["batters"]:
            log("전년 기록 그대로라 건너뜁니다")
            return
    last = old.get("last")
    try:
        got = find_last(now)
        if got:
            last = got
    except Exception as e:
        log("[직전 경기] 읽지 못했습니다:", e)
    if years.get(str(year)) == new and old.get("last") == last and old.get("debug") == LOG:
        print("변경 없음")
        return
    years[str(year)] = new
    out = {"updated": now.strftime("%Y-%m-%d %H:%M"), "years": years, "debug": LOG}
    if last:
        out["last"] = last
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    log("저장: %d년, 타자 %d명, 투수 %d명, 직전 경기 %s" % (year, len(new["batters"]), len(new["pitchers"]), "있음" if last else "없음"))


if __name__ == "__main__":
    main()
