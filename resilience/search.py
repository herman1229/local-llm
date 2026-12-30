"""Offline exact symbol matching, BM25, Chinese dense retrieval and RRF."""

import math
import re
import unicodedata
from collections import Counter
from . import ROOT, VERSION
from .assets import BASE, REVISION, verify
from .evaluate import fingerprint
from .spec import METRICS

KB = ROOT / "knowledge"
PREFIX = "为这个句子生成表示以用于检索相关文章："


def normalize(s):
    s = (
        unicodedata.normalize("NFKC", s)
        .lower()
        .replace("η_d", "ηd")
        .replace("eta_d", "ηd")
        .replace("rho", "ρ")
    )
    return re.sub("案例\\s*([1-6])", lambda m: "案例" + "一二三四五六"[int(m[1]) - 1], s)


def terms(s):
    out = []
    for word in re.findall(r"[a-zα-ω0-9]+|[一-鿿]+", normalize(s)):
        if "一" <= word[0] <= "鿿":
            out.extend(word[i : i + 2] for i in range(len(word) - 1))
        else:
            out.append(word)
    return out


def symbols(query):
    return [
        k
        for k, m in METRICS.items()
        if re.search(
            r"(?<![a-z0-9])" + re.escape(normalize(m["symbol"])) + r"(?![a-z0-9])", normalize(query)
        )
    ]


class Encoder:
    def __init__(self):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        verify()
        self.tokenizer = Tokenizer.from_file(str(BASE / "tokenizer.json"))
        self.tokenizer.enable_padding()
        opt = ort.SessionOptions()
        opt.intra_op_num_threads = 4
        self.session = ort.InferenceSession(
            str(BASE / "model.onnx"), opt, providers=["CPUExecutionProvider"]
        )

    def encode(self, texts):
        import numpy as np

        tokens = self.tokenizer.encode_batch(texts)
        if max(len(t.ids) for t in tokens) > 512:
            raise ValueError("知识卡或问题超过 512 token，请拆分")
        data = {
            key: np.array([getattr(t, attr) for t in tokens], dtype=np.int64)
            for key, attr in dict(
                input_ids="ids", attention_mask="attention_mask", token_type_ids="type_ids"
            ).items()
        }
        vectors = self.session.run(None, data)[0][:, 0, :]
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


class Index:
    def __init__(self, mode="hybrid", *, extra=None, encoder=None):
        self.mode = mode
        self.fixed = (KB / "fixed.md").read_text("utf-8").strip()
        self.cards = {
            p.stem: p.read_text("utf-8").strip()
            for p in sorted(KB.glob("*.md"))
            if p.stem not in ("README", "fixed")
        }
        if extra:
            self.cards.update(extra)
        self.hash = fingerprint(dict(fixed=self.fixed, cards=self.cards))
        self.texts = {}
        for k, card in self.cards.items():
            title, source, body = card.split("\n", 2)
            if not source.startswith("来源：") or "<|" in card:
                raise ValueError("无效卡片 " + k)
            self.texts[k] = title[2:] + "\n" + body
        self.tf = {k: Counter(terms(t)) for k, t in self.texts.items()}
        self.df = Counter(term for freq in self.tf.values() for term in freq)
        self.avg = sum(c.total() for c in self.tf.values()) / len(self.tf)
        if mode != "bm25":
            import numpy as np

            self.encoder = encoder or Encoder()
            texts = list(self.texts.values())
            self.emb = np.vstack(
                [self.encoder.encode(texts[i : i + 16]) for i in range(0, len(texts), 16)]
            )

    def bm25(self, query):
        n = len(self.cards)
        scores = {}
        for k, f in self.tf.items():
            norm = 1.5 * (0.25 + 0.75 * f.total() / self.avg)
            scores[k] = sum(
                math.log(1 + (n - self.df[t] + 0.5) / (self.df[t] + 0.5))
                * f[t]
                * 2.5
                / (f[t] + norm)
                for t in sorted(set(terms(query)))
                if f[t]
            )
        return scores

    def search(self, query):
        query = query.strip()
        if not query or len(query) > 240 or "<|" in query:
            raise ValueError("请输入 1–240 字的问题，不含模型控制标记")
        sparse = self.bm25(query)
        dense = {}
        if self.mode != "bm25":
            dense = dict(
                zip(self.cards, map(float, self.emb @ self.encoder.encode([PREFIX + query])[0]))
            )
        ids = symbols(query)
        ranks = Counter()
        if self.mode != "dense":
            for i, k in enumerate(sorted(sparse, key=sparse.get, reverse=True), 1):
                if sparse[k] > 0:
                    ranks[k] += 1 / (60 + i)
        if dense:
            for i, k in enumerate(sorted(dense, key=dense.get, reverse=True), 1):
                ranks[k] += 1 / (60 + i)
        if self.mode == "hybrid":
            for k in ids:
                ranks[k] += 1
            # Explicit case numbers distinguish otherwise similar acceptance tests.
            requested = set(re.findall("案例[一二三四五六]", normalize(query)))
            if requested:
                for k, card in self.cards.items():
                    scope = set(re.findall("案例[一二三四五六]", card.splitlines()[1]))
                    if scope & requested and k != "cases":
                        ranks[k] += 0.1
                    elif scope and k != "cases" and k not in ids:
                        ranks.pop(k, None)
        best_cos = max(dense.values(), default=0)
        best_lex = max(sparse.values())
        if self.mode == "bm25":
            accepted = best_lex >= 4
        elif self.mode == "dense":
            accepted = best_cos >= 0.60
        else:
            accepted = (
                bool(ids or requested) or best_cos >= 0.64 or (best_lex >= 3.5 and best_cos >= 0.52)
            )
        hits = []
        if accepted:
            for k, _ in ranks.most_common(3):
                card = self.cards[k]
                hits.append(
                    dict(
                        id=k,
                        file=f"knowledge/{k}.md",
                        source=card.splitlines()[1][3:],
                        text=card,
                        rrf=round(ranks[k], 6),
                        bm25=round(sparse[k], 4),
                        cosine=round(dense[k], 4) if dense else None,
                    )
                )
        return dict(
            query=query,
            version=VERSION,
            kb_sha256=self.hash,
            mode=self.mode,
            encoder=REVISION if dense else None,
            best_cos=round(best_cos, 4),
            best_bm25=round(best_lex, 4),
            hits=hits,
        )
