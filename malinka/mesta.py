#!/usr/bin/env python3
"""«Освободились ваши места»: на сайте отметили раскупленный сеанс, здесь раз в 5 минут смотрим зал kino.kz и пишем в личного бота.

Живёт на малинке в ~/premieres-imax/, запускает cron. Просьбы лежат в общей базе сайта: watch/<сеанс>/<имя>. База только читается.
База открыта только своим: рядом лежат slovo.txt (название чата, 600) и vhod.json (вход этого скрипта, создаётся сам, 600).
  mesta.py            боевой прогон
  mesta.py --dry      напечатать, что ушло бы, ничего не менять
Правило мест то же, что на сайте (index.html: plan, zone, rate). Меняешь там, меняй и здесь.
"""
import datetime as dt, json, os, random, re, subprocess, sys, time, urllib.error, urllib.request
from pathlib import Path

DB = "https://premieres-2frt5-default-rtdb.europe-west1.firebasedatabase.app/"
HALL = "https://api.kino.kz/new-mediator/seances/hall-plan-prices?city_id=2&seance_id="
STATE = Path(__file__).resolve().parent / "mesta.json"
REMOTE = Path.home() / "pomoshnik/bot/sync_remote.py"
ENTRY, WORD = STATE.with_name("vhod.json"), STATE.with_name("slovo.txt")
KEY = "AIzaSyDJyvPEM0_rfUR8joSdZl1OzZapAILwLYk"   # тот же открытый ключ, что в index.html
SITE = "https://kamneed.github.io/premieres/"      # ключ принимает вход только со страниц сайта
LIMIT = 30           # больше сеансов за прогон не смотрим
QUIET = 30 * 60      # об одном сеансе не чаще раза в полчаса
MON = "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split()
SHORT = {784: "Aport East", 99: "Есентай", 81: "Aport West", 830: "Арман MART", 831: "Арман Достык", 829: "Арман Asia Park", 839: "Алатау", 825: "Cinemax Dostyk", 140: "Lumiera", 827: "Kinoforum 15", 822: "Chaplin MEGA Park", 837: "Chaplin MEGA Alma-Ata"}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as f:
        return json.load(f)


def ask(url, data, method="POST"):
    r = urllib.request.Request(url, json.dumps(data).encode(), {"content-type": "application/json", "Referer": SITE}, method=method)
    with urllib.request.urlopen(r, timeout=20) as f:
        return json.load(f)


def enter():
    """Пропуск в базу на час. Нет своего входа или он больше не годится: заводим новый и называем слово."""
    try:
        e = json.loads(ENTRY.read_text())
        t = ask("https://securetoken.googleapis.com/v1/token?key=" + KEY, {"grant_type": "refresh_token", "refresh_token": e["rt"]})
        uid, rt, tok = t["user_id"], t["refresh_token"], t["id_token"]
    except (OSError, ValueError, KeyError) as x:
        if isinstance(x, OSError) and not isinstance(x, (FileNotFoundError, urllib.error.HTTPError)) or getattr(x, "code", 400) != 400:
            raise   # нет связи: старый вход не выбрасываем
        t = ask("https://identitytoolkit.googleapis.com/v1/accounts:signUp?key=" + KEY, {"returnSecureToken": True})
        uid, rt, tok = t["localId"], t["refreshToken"], t["idToken"]
    ask(f"{DB}in/{uid}.json?auth={tok}", WORD.read_text().strip(), "PUT")   # слово сменили: здесь будет 401
    fd = os.open(ENTRY, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump({"uid": uid, "rt": rt}, f)
    return tok


rnd = lambda v: int(v + 0.5) if v >= 0 else -int(-v + 0.4999999)  # как Math.round
mdn = lambda a: sorted(a)[len(a) // 2]


def plan(j):
    """[(ряд, строка из o/#/пробел, {клетка: (id места, номер)})], первый ряд у экрана. Залы приходят клетками или пикселями, экраном вверх или вниз."""
    r = j.get("result") or {}
    P = (r.get("hall_plan") or {}).get("places") or []
    if not P:
        return None
    ds, ys = r.get("discounts") or [], sorted({p["y"] for p in P})
    dy, at, top, n = mdn([b - a for a, b in zip(ys, ys[1:])]) if len(ys) > 1 else 1, {}, ys[0], 0
    for y in ys:
        if y - top >= dy / 2:
            n += 1; top = y
        at[y] = n
    L = [[] for _ in range(n + 1)]
    for p in P:
        L[at[p["y"]]].append(p)
    for l in L:
        l.sort(key=lambda p: p["x"])
    g = [b["x"] - a["x"] for l in L for a, b in zip(l, l[1:]) if b["x"] > a["x"]]
    u, x0, R = mdn(g) if g else 1, min(p["x"] for p in P), []
    for l in L:
        a, k, o = (l[0]["x"] - x0) / u, -1, []
        f = a - rnd(a)
        for p in l:
            k = max(k + 1, rnd((p["x"] - x0) / u - f)); o.append((k, p))
        R.append(o)
    W = max(l[-1][0] for l in R) + 1
    num = [int(m.group()) for l in L if (m := re.match(r"\d+", str(l[0]["row"]).strip()))]
    flip = sum((b > a) - (b < a) for a, b in zip(num, num[1:])) < 0
    if flip:
        R.reverse()
    out = []
    for l in R:
        c, ids = [" "] * W, {}
        for k0, p in l:
            k = W - 1 - k0 if flip else k0
            c[k] = "o" if p["status"] == 1 else "#"
            z = [d for d in ds if d["zone_id"] == p["place_type_id"]]
            ids[k] = (f'{p["id"]}:{next((i for i, d in enumerate(z) if "зросл" in d["discount_name"]), 0)}', p["place"])
        out.append((l[0][1]["row"], "".join(c), ids))
    return out


def best(r, imax, n):
    """Лучшая свободная группа из n в любимой зоне: (номер ряда, первая клетка) или None."""
    mids = sorted(((len(x[1]) - len(x[1].lstrip())) + len(x[1].rstrip()) - 1) / 2 for x in r)
    c, t, w, G = mids[len(mids) // 2], (2 / 3 if imax else 1 / 3) * (len(r) - 1), len(r[0][1]) / (4 if n > 4 else 6), []
    e = min(2, (len(r) - 1) // 2)
    for i, x in enumerate(r):
        if abs(i - t) > 1.01 or i < e or i >= len(r) - e:
            continue
        for k in range(len(x[1]) - n + 1):
            d = abs(k + (n - 1) / 2 - c)
            if x[1][k:k + n] == "o" * n and d <= w:
                G.append((abs(i - t) * 2 + d, i, k))
    return min(G)[1:] if G else None


def hall(sid):
    for k in range(3):   # двое сразу смотрят один зал: kino.kz одному ошибочно отвечает отказом, поэтому до трёх раз
        try:
            return plan(get(HALL + str(sid)))
        except urllib.error.HTTPError as e:
            if e.code not in (400, 409, 410, 500, 502, 503):
                raise
        time.sleep(1 + random.random() * 2)
    return None


def start(g):
    t = dt.datetime.strptime(g["d"] + " " + g["t"], "%Y-%m-%d %H:%M")
    return t + dt.timedelta(days=1) if t.hour < 6 else t


clean = lambda s, n: re.sub(r"[\x00-\x1f<>&*_`~\[\]]", " ", str(s))[:n].strip()


def text(sid, g, n, who, r, b):
    row, _, ids = r[b[0]]
    seats, t = [ids[k] for k in range(b[1], b[1] + n)], start(g)
    nums = [s[1] for s in seats]
    v = sorted(map(int, nums)) if all(x.isdigit() for x in nums) else []
    p = f"{v[0]}–{v[-1]}" if n > 1 and v and v[-1] - v[0] == n - 1 else ", ".join(nums)
    return "\n".join([f"🎟 Освободились ваши места: {clean(g['n'], 90)}", "",
        f"{t.day} {MON[t.month - 1]}, {g['t']}, {SHORT.get(g['c'], '')}{', ' if g['c'] in SHORT else ''}{clean(g['h'], 40)}",
        f"Ряд {row}, {'места' if n > 1 else 'место'} {p}. Просили: {', '.join(clean(w, 30) for w in who)}", "",
        f"Успеть взять: https://kino.kz/ru/movie/{int(g['m'])}/tickets/{sid}?cinemaId={int(g['c'])}&cityId=2&seats=" + ",".join(s[0] for s in seats)])


def send(msg, dry):
    if dry:
        return print(msg)
    subprocess.run([sys.executable, str(REMOTE), "outbox"], input=json.dumps({"text": msg}), text=True, check=True, stdout=subprocess.DEVNULL, timeout=30)


def jobs(watch, people, now):
    """{(сеанс, сколько мест): (данные, [имена])}: только будущие и только от людей с именем."""
    names, J = {str(v).lower(): str(v) for v in (people or {}).values()}, {}
    for sid, W in (watch or {}).items():
        for who, g in (W or {}).items():
            try:
                if who in names and sid.isdigit() and 1 <= int(g["k"]) <= 8 and start(g) > now:
                    J.setdefault((sid, int(g["k"])), (g, []))[1].append(names[who])
            except (KeyError, TypeError, ValueError):
                continue
    return dict(sorted(J.items(), key=lambda x: start(x[1][0]))[:LIMIT])


def main(dry=False):
    now, ts = dt.datetime.now(), time.time()
    try: st = json.loads(STATE.read_text())
    except (OSError, ValueError): st = {}
    try:
        q = "?auth=" + enter()
        J, new = jobs(get(DB + "watch.json" + q), get(DB + "people.json" + q), now), {}
    except (OSError, ValueError, KeyError) as e:
        bad = getattr(e, "code", 0) in (400, 401, 403) or isinstance(e, FileNotFoundError)
        print(now.strftime("%d.%m %H:%M"), "база не ответила:", type(e).__name__, getattr(e, "code", ""))
        if bad and ts - st.get("_vhod", 0) > 86400:   # сама не починится: одно предупреждение в сутки
            send("Афиша: не могу прочитать просьбы «Сообщить, когда освободятся». Похоже, поменялось название чата для входа.", dry)
            if not dry:
                st["_vhod"] = ts; STATE.write_text(json.dumps(st))
        return
    for (sid, n), (g, who) in J.items():
        key = f"{sid}-{n}"; s = new[key] = st.get(key, {"ok": False, "at": 0})
        try: r = hall(sid)
        except Exception as e:
            print(now.strftime("%d.%m %H:%M"), key, "не ответил:", type(e).__name__); continue
        if not r: continue
        b = best(r, "imax" in g["h"].lower(), n)
        if not b:
            s["ok"] = False
        elif not s["ok"] and ts - s["at"] > QUIET:
            send(text(sid, g, n, who, r, b), dry); s["at"], s["ok"] = ts, True; print(now.strftime("%d.%m %H:%M"), key, "сообщил, ряд", r[b[0]][0])
        time.sleep(0.3)
    if not dry:
        tmp = STATE.with_suffix(".tmp"); tmp.write_text(json.dumps(new)); os.replace(tmp, STATE)


if __name__ == "__main__":
    main("--dry" in sys.argv)
