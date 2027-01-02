import datetime as dt, vyshlo as v
D = dt.datetime; at = lambda *a: D(*a).timestamp() * 1000
E = {"a": {"title": "Фильм", "kind": "film", "prec": "day", "date": "2027-01-07", "at": None, "where": "В кино", "kz": 5},
     "b": {"title": "Сериал", "kind": "tv", "prec": "day", "date": "2027-01-07", "at": at(2027, 1, 7, 21), "where": "HBO Max"},
     "c": {"title": "Месяц", "kind": "game", "prec": "month", "date": "2027-01"},
     "d": {"title": "Битая", "kind": "film", "prec": "day", "date": ""}}
ids = lambda now, seen=(): [x[1] for x in v.fresh(E, now, seen)]
assert ids(D(2027, 1, 6, 22)) == []
assert ids(D(2027, 1, 7, 10)) == ["a"]                       # сериал ещё не вышел: он в 21:00
assert ids(D(2027, 1, 7, 21, 7)) == ["a", "b"]
assert ids(D(2027, 1, 8, 10), ["a 2027-01-07"]) == ["b"]      # второй раз не пишем
assert ids(D(2027, 1, 9, 10)) == []                          # старое не сыпем
E["a"]["date"] = "2027-02-01"; assert ids(D(2027, 2, 1, 10), ["a 2027-01-07"]) == ["a"]   # перенос даты
F = [{"id": 5, "name": "Другое", "name_origin": ""}]
assert v.text("a", E["a"], 0, F) == "🎬 Сегодня вышло: «Фильм»\nКино, билеты в продаже\n\nhttps://kamneed.github.io/premieres/#a"
assert "\nКино\n" in v.text("a", E["a"], 0, []) and "Вчера" in v.text("b", E["b"], 1, []) and "Сериал, HBO Max" in v.text("b", E["b"], 1, F)
print("ок")
