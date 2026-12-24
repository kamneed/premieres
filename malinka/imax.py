#!/usr/bin/env python3
"""Ждём IMAX: раз в полчаса смотрит расписание kino.kz (Алматы) и пишет в личного бота, когда у фильма появились сеансы IMAX.

Живёт на малинке в ~/premieres-imax/, запускает cron. Сообщение кладёт в исходящие бота помощника, сам в Telegram не ходит.
  imax.py            боевой прогон
  imax.py --dry      напечатать, что ушло бы, ничего не менять
  imax.py --hello    одно сообщение «слежу» для проверки доставки
FILMS: (id фильма на kino.kz, название, после какой даты перестать следить)
"""
import datetime as dt, json, os, subprocess, sys, time, urllib.parse, urllib.request
from pathlib import Path

FILMS = [(12344, "Мстители: Доктор Дум", "2027-02-10")]
STATE = Path(__file__).resolve().parent / "state.json"
REMOTE = Path.home() / "pomoshnik/bot/sync_remote.py"
FAIL_H = 24          # столько часов подряд kino.kz не отвечает: сказать один раз
MON = "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split()


def ask(film, date):
    q = urllib.parse.quote(json.dumps({"0": {"json": {"id": film, "date": date}}}))
    r = urllib.request.Request("https://kino.kz/api/trpc/sessions.getSessions?batch=1&input=" + q, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(r, timeout=25) as f:
        return json.load(f)[0]["result"]["data"]["json"]


def imax(film, today):
    """{дата: {кинотеатр: [время]}} только залы IMAX."""
    dates, out = sorted(d for d in ask(film, today).get("available_dates") or [] if d >= today), {}
    for d in dates:
        time.sleep(0.3)
        for x in ask(film, d).get("sessions") or []:
            if "imax" in x["hall"]["name"].lower() or x["hall"].get("imax") or x["session"].get("is_imax"):
                out.setdefault(d, {}).setdefault(x["cinema"]["name"], []).append(f'{x["session"]["hour"]}:{x["session"]["minutes"]}')
    return out


def text(name, film, found, fresh):
    L = [f"🎬 Открыли IMAX: «{name}»", ""]
    for d in fresh[:7]:
        y, m, a = map(int, d.split("-"))
        for c, t in found[d].items():
            L.append(f"{a} {MON[m-1]}, {c}: {', '.join(sorted(t, key=lambda s: (int(s[:2]) < 6, s)))}")
    if len(fresh) > 7:
        L.append(f"и ещё дней: {len(fresh) - 7}")
    return "\n".join(L + ["", f"Билеты: https://kino.kz/ru/movie/{film}?date={fresh[0]}"])


def send(msg, dry):
    if dry:
        return print(msg)
    subprocess.run([sys.executable, str(REMOTE), "outbox"], input=json.dumps({"text": msg}), text=True, check=True, stdout=subprocess.DEVNULL, timeout=30)


def save(st):
    tmp = STATE.with_suffix(".tmp"); tmp.write_text(json.dumps(st, ensure_ascii=False)); os.replace(tmp, STATE)


def main(dry):
    now = dt.datetime.now(); today = now.date().isoformat()
    try: st = json.loads(STATE.read_text())
    except (OSError, ValueError): st = {}
    for film, name, until in FILMS:
        if today > until: continue
        s = st.setdefault(str(film), {"seen": [], "ok": now.isoformat(), "warned": False})
        try:
            found = imax(film, today)
        except Exception as e:
            print(now.strftime("%d.%m %H:%M"), name, "не ответил:", type(e).__name__)
            if not s["warned"] and now - dt.datetime.fromisoformat(s["ok"]) > dt.timedelta(hours=FAIL_H):
                send(f"⚠️ Сутки не могу проверить IMAX на «{name}»: kino.kz не отвечает или поменял расписание. Скажи в чате premieres.", dry); s["warned"] = True
            continue
        s["ok"], s["warned"] = now.isoformat(), False
        fresh = [d for d in sorted(found) if d not in s["seen"]]
        # первый раз пишем всегда, потом только если открыли сразу новую неделю (3+ новых дня), чтобы не сыпать каждый день
        if fresh and (not s["seen"] or len(fresh) >= 3):
            send(text(name, film, found, fresh), dry); s["seen"] = sorted({*s["seen"], *fresh})
        print(now.strftime("%d.%m %H:%M"), name, "дней с IMAX:", len(found), "новых:", len(fresh))
    if not dry: save(st)


if __name__ == "__main__":
    if "--hello" in sys.argv: send(f"🎬 Слежу за IMAX на «{FILMS[0][1]}». Проверяю kino.kz раз в полчаса, напишу, как только откроют сеансы.", False)
    else: main("--dry" in sys.argv)
