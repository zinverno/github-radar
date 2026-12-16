"""Read-only retrieval. No candidate's model output or reference answer is a feature."""

import re

from tools.r11 import study, unseen
from tools.r11.publish import key
from tools.r11.unseen import read

QUERIES = [
    "artificial intelligence machine learning training neural networks inference models",
    "language model LLM agent tools MCP integrations AI assistant plugins",
    "speech recognition transcription image detection computer vision deep learning",
    "智能体工具 大语言模型 机器学习 语音识别 图像生成",
    "ИИ обучение нейросетей распознавание речи встроенный помощник",
]
SIGNAL = re.compile(
    r"(?i)\b(?:ai|artificial intelligence|ml|llms?|vllm|mlx|mlops|mlflow|aiops|rag|"
    r"machine learning|deep learning|reinforcement learning|neural|embeddings?|"
    r"agentic|ai agents?|mcp|model context protocol|chatbot|gpt\w*|chatgpt|openai|"
    r"gemini|copilot|ollama|codex|claude|anthropic|llama\w*|hugging\s?face|"
    r"openclaw|inference|tensorflow|onnx|pytorch|keras|transformers|fine.tun\w+|"
    r"speech (?:recognition|synthesis)|speech.to.text|text.to.speech|whisper|"
    r"transcri(?:ption|be)|computer vision|ocr|object detection|semantic search|"
    r"image (?:recognition|generation|segmentation)|diffusion model|ии|ки)\b|"
    r"智能体|模型训练|人工智能|大模型|大语言模型|机器学习|深度学习|神经网络|智能助手|"
    r"(?:图像|语音|手写|文字)识别|推理引擎|機械学習|生成AI|인공지능|머신러닝|"
    r"нейросет|распознаван\w+ речи|машинн\w+ обучен|языков\w+ модел"
)
FUNCTION = re.compile(
    r"(?i)\b(?:using|enables?|support\w*|includes?|powered|runs?|use[sd]?|optional|"
    r"plug.?ins?|integrat\w*|built.in|for|train\w*|deploy\w*|generate\w*|server|"
    r"detect\w*|assistant|features?|install\w*|api|compatible|помощник|поддерж\w*)\b|"
    r"插件|集成|支持|使用|功能|可选|提供|自动"
)
DISTRACTOR = re.compile(
    r"(?i)\b(?:contributors?|sponsors?|roadmap|donat\w*|supporters?|planned|"
    r"acknowledg\w*|advert\w*|coming soon|credits|thanks|todo|not supported)\b|"
    r"赞助|致谢|计划|鸣谢|благодарност"
)
THRESHOLD = 50


def semantic(root):
    """Match both the existing MiniLM introductions and the full passage index."""
    import numpy as np

    from github_radar import local_search, passages

    meta = read(root, "local-index")
    ids = sorted(map(int, meta["rows"]))
    folder = root.parent / "local"
    mini = local_search.matrix(folder, meta["digest"], len(ids))
    sims = (mini @ local_search.encoder(folder)(QUERIES).T).max(axis=1)
    raw = passages.load(folder, meta["passages"]["digest"])
    start = np.r_[0, np.flatnonzero(np.diff(raw["id"])) + 1]
    if not np.array_equal(raw["id"][start], ids):
        raise ValueError("passage membership")
    tok, table = passages.model(folder)
    query = np.stack(
        [passages.unit(tok.encode(s, add_special_tokens=False).ids, table) for s in QUERIES]
    ).T
    values = np.empty(len(raw), dtype=np.float32)
    for j in range(0, len(raw), 4096):
        block = raw["v"][j : j + 4096].astype(np.float32)
        values[j : j + 4096] = (block @ query).max(axis=1) / np.linalg.norm(block, axis=1)
    out = {}
    for i, a, end, intro in zip(ids, start, [*start[1:], len(raw)], sims, strict=True):
        best = np.argsort(-values[a:end], kind="stable")[:4] + a
        out[str(i)] = [
            round(float(intro) * 100),
            [[int(raw["line"][j]), round(float(values[j]) * 100)] for j in best],
        ]
    return out


def neighbors(root):
    """Fit on two earlier, disjoint development sets only. Never read the target grades."""
    import numpy as np

    from github_radar.local_search import checksum

    folder = root / "reranked/indexes"
    (path,) = folder.glob("*.json")
    meta = read(folder, path.stem)
    matrix = path.with_suffix(".f32")
    if meta["dimension"] != 4096 or checksum(matrix) != meta["sha256"]:
        raise ValueError("changed Qwen matrix")
    ids = meta["ids"]
    x = np.memmap(matrix, dtype="<f4", mode="r", shape=(len(ids), 4096))
    idx = {i: j for j, i in enumerate(ids)}
    training = {}
    for tag in ("r115", "r116"):
        for case in read(root, tag + "-labels")["cases"]:
            if case["role"] != "unknown" and case["id"] in idx:
                training[case["id"]] = int(case["role"] != "other")
    basis = x[[idx[i] for i in training]]
    similarities = x @ basis.T
    labels = np.array(list(training.values()))

    # Exclude exact / normalized duplicates, same ID and close copies per query.
    def prints(i):
        d = study.source(root, i)
        return unseen.fingerprints(study.full(root, d)) | {key([s for _, s in d["analysis_lines"]])}

    trainprints = [prints(i) for i in training]
    out = {}
    for i, sims in zip(ids, similarities, strict=True):
        if i in training:
            continue
        same = prints(i)
        nearest = [j for j in np.argsort(-sims) if sims[j] < 0.92 and not same & trainprints[j]][:7]
        if len(nearest) == 7:
            out[str(i)] = int(labels[nearest].sum())
    return out


def locate(raw, features):
    """Return a risk rank and source indexes, not a classification."""
    intro, matches = features
    semantic_hits = {n: s for n, s in reversed(matches)}
    ranked, headers = [], []
    section = None
    for j, (n, line) in enumerate(raw):
        if line.startswith("#"):
            section = j
        headers.append(section)
        text = re.sub(r"https?://\S+", "", line)
        hits = {m.lower() for m in SIGNAL.findall(text)}
        sem = semantic_hits.get(n, 0)
        if not hits and not sem:
            continue
        noise = DISTRACTOR.search(text) or (
            section is not None and DISTRACTOR.search(raw[section][1])
        )
        bonus = 12 * bool(FUNCTION.search(text)) + 7 * (j < 12)
        score = (
            34 * bool(hits) + 6 * min(len(hits), 3) + bonus + max(0, sem - 30) - 42 * bool(noise)
        )
        ranked.append((score, j))
    ranked.sort(key=lambda t: (-t[0], t[1]))
    score = (ranked[0][0] if ranked else 0) + max(0, intro - 25) // 2
    score += min(12, sum(3 for s, _ in ranked[1:] if s >= 40))
    return score, [j for s, j in ranked if s > 0], headers


def select(candidates, size, quota):
    if not 0 < size <= 150 or not 1 <= quota <= 20 or len(candidates) > size:
        raise ValueError("invalid review block")
    return sorted(
        (i for i in candidates if candidates[i] >= THRESHOLD),
        key=lambda i: (-candidates[i], int(i)),
    )[: size * quota // 150]


def rank(root, rows, signals, votes):
    scores = {}
    for s, row in rows.items():
        if row["technical"] and row["first"] == "other":
            doc = study.source(root, int(s))
            text, _, _ = locate(study.full(root, doc), signals.get(s, [0, []]))
            scores[s] = text + (4 * votes[s] - 14 if s in votes else 0)
    return scores
