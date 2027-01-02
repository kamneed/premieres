#!/usr/bin/env python3
"""«Сегодня вышло»: в день премьеры с сайта пишем в личного бота, чтобы вышедшее не терялось. Вся афиша, а не только «Жду» (Адиль 02.01.2027).

Живёт на малинке в ~/premieres-imax/, запускает cron каждые полчаса с 10 до 22. Сообщение кладёт в исходящие бота помощника.
  vyshlo.py                     боевой прогон
  vyshlo.py --dry               напечатать, что ушло бы, ничего не менять
  vyshlo.py --dry 2027-01-07T10:07   то же, как будто сейчас это время
Проверка: python3 malinka/vyshlo_test.py
"""
import datetime as dt, json, os, re, subprocess, sys, time, urllib.parse, urllib.request
from pathlib import Path

SITE = "https://kamneed.github.io/premieres/"
STATE = Path(__file__).resolve().parent / "vyshlo.json"
REMOTE = Path.home() / "pomoshnik/bot/sync_remote.py"
KINDS = {"tv": "Сериал", "film": "Кино", "game": "Игра", "music": "Музыка", "book": "Книга"}
FAIL_H = 24          # столько часов подряд сайт не отвечает: сказать один раз


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=25) as f:
        return json.load(f)


def afisha(now):
    """Фильмы kino.kz (Алматы), на которые есть сеансы."""
    q = json.dumps({"0": {"json": {"startDate": now.date().isoformat(), "endDate": (now.date() + dt.timedelta(45)).isoformat()}}})
    return get("https://kino.kz/api/trpc/sessions.findMovies?batch=1&input=" + urllib.parse.quote(q))[0]["result"]["data"]["json"]


norm = lambda t: re.sub(r"[^a-zа-я0-9]+", " ", str(t or "").lower().replace("ё", "е")).strip()   # как nmz() на сайте


def tickets(e, films):
    return any(f["id"] == e.get("kz") or norm(f["name"]) == norm(e["title"]) or (norm(e.get("en")) and norm(f.get("name_origin")) == norm(e["en"]))
               for f in films)


def fresh(events, now, seen):
    """[(ключ, id, событие, дней назад)]: вышло сегодня или вчера и ещё не сообщали. Дату перенесли: ключ другой, сообщим заново."""
    out = []
    for i, e in events.items():
        if e.get("prec") != "day":
            continue
        try:
            t = dt.datetime.fromtimestamp(e["at"] / 1000) if isinstance(e.get("at"), (int, float)) else dt.datetime.fromisoformat(e["date"])
        except (KeyError, TypeError, ValueError):
            continue
        n, k = (now.date() - t.date()).days, f"{i} {t.date()}"
        if t <= now and n in (0, 1) and k not in seen:
            out.append((k, i, e, n))
    return out


def text(i, e, n, films):
    kind = e.get("kind")
    where = "билеты в продаже" if kind == "film" and tickets(e, films) else "" if e.get("where") in ("", None, "В кино", "Кинотеатр") else e["where"]
    return f"🎬 {'Вчера' if n else 'Сегодня'} вышло: «{e['title']}»\n{', '.join(x for x in (KINDS.get(kind, ''), where) if x)}\n\n{SITE}#{urllib.parse.quote(i)}".replace("\n\n\n", "\n\n")


def send(msg, dry):
    if dry:
        return print(msg, end="\n\n")
    subprocess.run([sys.executable, str(REMOTE), "outbox"], input=json.dumps({"text": msg}), text=True, check=True, stdout=subprocess.DEVNULL, timeout=30)


def save(st):
    tmp = STATE.with_suffix(".tmp"); tmp.write_text(json.dumps(st, ensure_ascii=False)); os.replace(tmp, STATE)


def main(dry, now):
    try: st = json.loads(STATE.read_text())
    except (OSError, ValueError): st = {"seen": [], "ok": now.isoformat(), "warned": False}
    stamp = now.strftime("%d.%m %H:%M")
    try:
        events = get(f"{SITE}events.json?t={int(time.time())}")
    except Exception as x:
        print(stamp, "афиша не ответила:", type(x).__name__)
        if not st["warned"] and now - dt.datetime.fromisoformat(st["ok"]) > dt.timedelta(hours=FAIL_H):
            send("⚠️ Сутки не могу прочитать афишу премьер, о новинках не сообщу. Скажи в чате premieres.", dry); st["warned"] = True
        return None if dry else save(st)
    st["ok"], st["warned"] = now.isoformat(), False
    L = fresh(events, now, st["seen"])
    films = []
    if L:
        try: films = afisha(now)
        except Exception as x: print(stamp, "kino.kz не ответил, пишу без билетов:", type(x).__name__)
    for k, i, e, n in L:
        send(text(i, e, n, films), dry)
        st["seen"] = [*st["seen"], k][-200:]
        if not dry: save(st)      # сразу: сбой на следующем не пришлёт это второй раз
    if L: print(stamp, "сообщили:", len(L))
    if not dry: save(st)


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if x != "--dry"]
    if a and "--dry" not in sys.argv: sys.exit("время можно задать только вместе с --dry")
    main("--dry" in sys.argv, dt.datetime.fromisoformat(a[0]) if a else dt.datetime.now())
