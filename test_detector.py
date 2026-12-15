import json

from detector import Detector

d = Detector(json.load(open("law_aliases.json", encoding="utf-8")))


def got(text):
    return [(x["law_id"], x["article"], x["point_article"], x["subpoint_article"]) for x in d.detect(text)]


CASES = {
    "пп. 1, 2 и 3 п. 2 ст. 3 НК РФ": [(15, "3", "2", "1"), (15, "3", "2", "2"), (15, "3", "2", "3")],
    "подпункту 2 пунта б статьи 22 НК РФ": [(15, "22", "б", "2")],
    "в статьях 5 и 6 Трудового кодекса": [(10, "5", None, None), (10, "6", None, None)],
    "п. 1 ст. 5, п. 2 ст. 6 УК РФ": [(13, "5", "1", None), (13, "6", "2", None)],
    "пункт 5 части 2 статьи 7 УК РФ": [(13, "7", "2", "5")],
    "статья 5, пункт 2 УК РФ": [(13, "5", "2", None)],
    "ст. 34 рандомного кодекса": [],
}

failed = [(t, got(t)) for t, want in CASES.items() if got(t) != want]
print(f"{len(CASES) - len(failed)}/{len(CASES)}", failed)
assert not failed
