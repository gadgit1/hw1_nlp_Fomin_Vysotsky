"""Извлечение юридических ссылок: регулярки для «пункт/статья» + префиксное дерево названий законов."""
import re
from functools import lru_cache
from itertools import product

import pymorphy3

morph = pymorphy3.MorphAnalyzer()
WORD = re.compile(r"[a-zа-я0-9]+")


def normalize(text: str) -> str:
    # длина строки не меняется, поэтому позиции совпадают с исходным текстом
    return text.lower().replace("ё", "е")


@lru_cache(maxsize=200_000)
def lemma(word: str) -> str:
    return morph.parse(word)[0].normal_form.replace("ё", "е")


MARKERS = {
    "sub": r"подпунк?т(?:а|у|ом|е|ы|ов|ам|ами|ах)?\b|подп\.|пп\.|п\.п\.|п/п\.?",
    "point": r"пунк?т(?:а|у|ом|е|ы|ов|ам|ами|ах)?\b|п\.",
    "part": r"част(?:ь|и|ью|ей|ям|ями|ях)\b|ч\.",
    "article": r"стать(?:я|и|е|ю|ей|ями|ям|ях)\b|статей\b|ст\.(?:\s*ст\.)?",
}
VALUE = r"(?:\d+(?:[.\-]\d+)*|[а-яa-z](?![а-яa-z0-9./])\)?)"
SEP = r"(?:\s*,\s*(?:(?:и|или)\s+)?|\s+(?:и|или)\s+)"
SEGMENT = re.compile(
    r"(?<![а-яa-z])(?:" + "|".join(f"(?P<{k}>{v})" for k, v in MARKERS.items()) + r")"
    rf"\s*(?P<values>{VALUE}(?:{SEP}{VALUE})*)"
)
CHAIN_GAP = re.compile(r"[\s,]*(?:(?:в|из|и|или)\s+)?")
LAW_GAP = re.compile(r"[\s,«\"“(]*")
LAW_PREFIX = re.compile(r"[\s,«\"“(]*(?:федеральн|закон|фз)")
MAX_PREFIX_TOKENS = 15


class Detector:
    def __init__(self, aliases: dict):
        self.trie: dict = {}
        # при совпадающих названиях выигрывает меньший law_id
        for law_id, names in sorted(aliases.items(), key=lambda kv: int(kv[0])):
            for name in names:
                node = self.trie
                for word in WORD.findall(normalize(name)):
                    node = node.setdefault(lemma(word), {})
                if node is not self.trie:
                    node.setdefault(None, int(law_id))

    def _match(self, tokens, start):
        node, found = self.trie, None
        for match in tokens[start:]:
            node = node.get(lemma(match.group()))
            if node is None:
                break
            found = node.get(None, found)
        return found

    def _law_after(self, text, pos):
        """law_id названия, стоящего сразу после ссылки, либо None."""
        tokens = []
        for match in WORD.finditer(text, pos):
            tokens.append(match)
            if len(tokens) == 80:
                break
        if not tokens or not LAW_GAP.fullmatch(text, pos, tokens[0].start()):
            return None
        law_id = self._match(tokens, 0)
        if law_id is None and LAW_PREFIX.match(text, pos):
            # «Федерального закона от 01.01.2000 № 1-ФЗ ...»
            for i in range(1, min(len(tokens), MAX_PREFIX_TOKENS)):
                if SEGMENT.search(text, pos, tokens[i].end()):
                    break
                law_id = self._match(tokens, i)
                if law_id is not None:
                    break
        return law_id

    def detect(self, raw: str) -> list[dict]:
        text = normalize(raw)
        chains: list[list[re.Match]] = []
        for seg in SEGMENT.finditer(text):
            if chains and CHAIN_GAP.fullmatch(text, chains[-1][-1].end(), seg.start()):
                chains[-1].append(seg)
            else:
                chains.append([seg])

        links = []
        for chain in chains:
            law_id = self._law_after(text, chain[-1].end())
            if law_id is None:
                continue
            for article, point, sub in expand(chain, raw):
                links.append({"law_id": law_id, "article": article,
                              "point_article": point, "subpoint_article": sub})
        return links


def expand(chain, raw):
    """Разворачивает цепочку в тройки (статья, пункт/часть, подпункт)."""
    segments = []
    for seg in chain:
        kind = next(k for k in MARKERS if seg[k])
        start, end = seg.span("values")
        # значения берём из исходного текста, чтобы сохранить регистр и «ё»
        values = [v.rstrip(")") for v in re.split(SEP, raw[start:end].lower())]
        segments.append((kind, values))

    # прямой порядок «статья 5, пункт 2» приводим к обычному «пункт 2 статьи 5»
    if segments[0][0] == "article" and segments[-1][0] != "article":
        segments.reverse()

    result, pending = [], []

    def flush(articles):
        for article in articles:
            for group in pending or [{}]:
                kinds = dict(group)
                # «пункт 2 части 1»: пункт внутри части играет роль подпункта
                if "part" in kinds and "point" in kinds and "sub" not in kinds:
                    kinds["sub"] = kinds.pop("point")
                points = kinds.get("part") or kinds.get("point") or [None]
                for point, sub in product(points, kinds.get("sub", [None])):
                    result.append((article, point, sub))

    rank = {"sub": 0, "point": 1, "part": 2}
    for kind, values in segments:
        if kind == "article":
            values = [v for v in values if v[0].isdigit()]
            flush(values)
            pending = []
            continue
        # уровень не выше предыдущего начинает новую группу: «п. 1 и п. 2»
        if pending and rank[kind] > max(rank[k] for k in pending[-1]):
            pending[-1][kind] = values
        else:
            pending.append({kind: values})
    if segments[-1][0] != "article":
        flush([None])
    return result
