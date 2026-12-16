"""Conservative extractive baseline. Only document lines enter either operation."""

import math
import re
from collections import Counter, defaultdict
from hashlib import blake2b
from heapq import nlargest
from itertools import combinations

MODEL = "readme-patterns-3"
VECTOR = "readme-tfidf-3"
DIM = 1 << 24
# Stable bilingual task vocabulary. Patterns match statements, never repository metadata.
TASKS = {
    "semantic": (
        "Поиск по смыслу",
        "Semantic search",
        r"semantic (?:search|retrieval)|vector search|поиск по смыслу|семантическ\w+ "
        r"поиск|语义搜索|语义检索|ベクトル検索",
    ),
    "notes": (
        "Заметки",
        "Notes",
        r"\bnotes?[- ]taking\b|\byour notes\b|"
        r"markdown notes|заметк|笔记(?:应用|管理|软件|工具|编辑器)|ノート管理",
    ),
    "knowledge": (
        "Базы знаний",
        "Knowledge bases",
        r"knowledge (?:bases?|graphs?|management)|баз\w+ знаний|知识库|知识图谱",
    ),
    "documents": (
        "Обработка документов",
        "Document processing",
        r"\b(?:ocr|"
        r"pdfs?|document (?:parser|processing|extraction))\b|распознаван\w+ текста|文档解析",
    ),
    "agents": (
        "ИИ-агенты",
        "AI agents",
        r"\b(?:ai|llm|coding|autonomous|language model)[ -]agents?\b|agentic (?:workflow|"
        r"coding)|ИИ-агент|智能体",
    ),
    "models": (
        "Языковые модели",
        "Language models",
        r"\b(?:llms?|"
        r"large language models?|language model inference)\b|языков\w+ модел|大语言模型|大模型",
    ),
    "code": (
        "Помощь в разработке",
        "Coding assistants",
        r"coding (?:assistant|agent)|code (?:generation|assistant|completion|review)|编程助手|"
        r"генераци\w+ кода",
    ),
    "training": (
        "Обучение моделей",
        "Model training",
        r"fine[- ]tun(?:e|"
        r"ing)|model training|train(?:ing)? (?:your |a )?model|обучени\w+ модел|微调",
    ),
    "images": (
        "Генерация изображений",
        "Image generation",
        r"image generation|text.to.image|generate images|生成图像|генерац\w+ изображен",
    ),
    "audio": (
        "Звук и речь",
        "Audio and speech",
        r"text.to.speech|speech.to.text|speech recognition|voice clon|audio (?:processing|"
        r"generation)|语音|синтез речи",
    ),
    "video": (
        "Видео",
        "Video",
        r"\bvideo (?:editor|editing|generation|processing|streaming|player)|text.to.video|"
        r"视频生成|видеоредактор",
    ),
    "graphics": (
        "Графика",
        "Graphics",
        r"rendering engine|3d (?:rendering|graphics|engine)|\bwebgl\b|3d.график|渲染引擎",
    ),
    "games": (
        "Игры",
        "Games",
        r"\bgame (?:development|engine|framework)|\bgames? built|игров\w+ движ|游戏引擎",
    ),
    "storage": (
        "Хранение данных",
        "Data storage",
        r"\b(?:databases?|data storage|key.value store|object storage)\b|баз\w+ данных|数据库",
    ),
    "analytics": (
        "Анализ данных",
        "Data analysis",
        r"data (?:science|analysis|analytics|visualization)|анализа данных|数据分析",
    ),
    "monitor": (
        "Наблюдаемость",
        "Observability",
        r"\b(?:monitoring|observability|distributed tracing)\b|мониторинг|监控",
    ),
    "network": (
        "Сетевые сервисы",
        "Networking",
        r"\b(?:networking|reverse proxy|vpn|network protocol|http proxy|tcp/ip)\b|прокси|网络代理",
    ),
    "security": (
        "Безопасность",
        "Security",
        r"\b(?:vulnerability|encryption|security (?:scanner|analysis)|cryptography|"
        r"authentication)\b|шифрован|漏洞|加密",
    ),
    "tools": (
        "Командная строка",
        "Command line",
        r"\bcommand.line (?:tool|interface|utility)|\bcli (?:tool|utility|application)|"
        r"命令行工具|командной строки",
    ),
    "web": (
        "Веб-разработка",
        "Web development",
        r"web (?:framework|applications?|development)|frontend (?:framework|development)|"
        r"веб.приложен|前端框架",
    ),
    "mobile": (
        "Мобильные приложения",
        "Mobile applications",
        r"(?:android|mobile|ios) (?:apps?|application|development)\b|мобильн\w+ прилож|安卓应用",
    ),
    "automation": (
        "Автоматизация",
        "Automation",
        r"workflow automation|browser automation|automate (?:your|repetitive)|automation "
        r"(?:tool|platform)|自动化|автоматизац",
    ),
    "deploy": (
        "Развёртывание",
        "Deployment",
        r"kubernetes (?:cluster|operator)|continuous (?:delivery|deployment)|container "
        r"orchestration|部署工具",
    ),
    "compiler": (
        "Языки и компиляторы",
        "Languages and compilers",
        r"\b(?:compiler|programming language|interpreter)\b|компилятор|编译器",
    ),
    "chat": (
        "Общение",
        "Messaging",
        r"\b(?:messaging|"
        r"chat) (?:application|platform|client|server|bot)|\bchatbot|即时通讯|чат.бот",
    ),
    "files": (
        "Файлы и синхронизация",
        "Files and sync",
        r"file (?:manager|sharing|transfer|synchronization)|backup (?:tool|solution)|"
        r"файлов\w+ менеджер|文件管理",
    ),
    "learning": (
        "Обучение",
        "Learning",
        r"\btutorials?\b|learn (?:how|to)|online course|учебн\w+ курс|教程",
    ),
}
RX = {k: re.compile(v[2], re.I) for k, v in TASKS.items()}
NAMES = {k: list(v[:2]) for k, v in TASKS.items()}
IGNORE = re.compile(
    r"(?i)contributors?|contributing|sponsors?|acknowledg|built (?:using|with)|thanks "
    r"to|powered by github|^install|^requirements|developed with|开发者指南"
)
AI = re.compile(
    r"(?i)\b(?:AI[- ](?:powered|agent|assistant|native|driven|coding|platform|model|"
    r"tool)|LLM[- ](?:based|powered|agent|inference|serving)|coding agents?|machine "
    r"learning|deep learning|generative AI|large language models?|text.to.(?:speech|"
    r"image|video)|diffusion model|neural network)\b|人工智能|智能体|大语言模型|ИИ-агент|нейросет"
)
FEATURE = re.compile(
    r"(?i)optional|also (?:offers|supports)|integrat(?:e|ion)|plugin|extension|опционал|可选"
)
SUPPORT = re.compile(
    r"(?i)supports?|compatible|integration|plugin|install (?:in|for)|works (?:in|"
    r"with)|skills? for|поддерж|支持"
)
COMPARE = re.compile(r"(?i)compar|benchmark|versus|\bvs\b|сравн|对比")
TOOLS = {"claude": re.compile(r"(?i)\bclaude[ -]code\b"), "codex": re.compile(r"(?i)\bcodex\b")}
TECH = re.compile(
    r"(?i)\b(?:Python|Rust|GoLang|JavaScript|TypeScript|Kotlin|Java|Swift|CMake|"
    r"SQLite|React|Docker|Linux|Postgres(?:ql)?|Redis|PyTorch|Kubernetes|Vue|"
    r"Node\.js)\b"
)
PRODUCT = re.compile(
    r"(?i)\b(?:library|framework|platform|application|toolkit|cli|server|editor|"
    r"plugin|extension|database|client|sdk|engine|service|compiler)\b"
)


def analyze(lines):
    tasks = {}
    evidence = {}
    tools = {}
    technologies = {}
    product = None
    role = "unknown"
    intro = None
    for pos, (n, s) in enumerate(lines):
        for k, rx in TOOLS.items():
            if rx.search(s):
                label = (
                    "mention"
                    if IGNORE.search(s)
                    else (
                        "comparison"
                        if COMPARE.search(s)
                        else "support"
                        if SUPPORT.search(s)
                        else "mention"
                    )
                )
                if k not in tools or label == "support":
                    tools[k] = label
                    evidence[k] = n
        if IGNORE.search(s):
            continue
        if not intro and len(s) >= 26 and not s.startswith(("|", "$", "[")):
            intro = [n, s[:220]]
        if pos < 18 and AI.search(s):
            if pos < 6 and not FEATURE.search(s):
                role = "primary"
                evidence["ai"] = n
            elif FEATURE.search(s) and role != "primary":
                role = "auxiliary"
                evidence["ai"] = n
        if not product and pos < 12 and (m := PRODUCT.search(s)):
            product = m[0].lower()
            evidence["product"] = n
        for match in TECH.finditer(s):
            technologies.setdefault(match[0].lower(), n)
        if pos < 70 and not s.startswith(("[", "`")):
            for k, rx in RX.items():
                if rx.search(s):
                    tasks.setdefault(k, n)
    if (
        role == "unknown"
        and not any(k in tasks for k in ("agents", "models", "code", "images", "training"))
        and product
        and tasks
        and not any(AI.search(s) for _, s in lines)
    ):
        role = "other"
        evidence["ai"] = evidence["product"]
    return dict(
        tasks=tasks,
        role=role,
        tools=tools,
        evidence=evidence,
        product=product,
        tech=technologies,
        intro=intro,
    )


STOP = set(
    "the and for you with that from this are your use can not all any how will what "
    "but see one new using used have was has into more out only also open source "
    "project readme file files run install installation license download getting "
    "started support supports build code example version quick start features please "
    "make usage default help setup github npm pip http https local system tool tools "
    "work get available works other about data based simple free first time like via "
    "each when then such just without commands command following add windows linux "
    "macos users user".split()
)
LANGUAGES = set(
    "english french german japanese русский español spanish italian chinese korean russian "
    "portuguese arabic dutch français hindi turkish brazilian turkish vietnamese polish "
    "simplified traditional translations translation language-switch deutsch".split()
)
STOP.update(
    LANGUAGES
    | set(
        "nbsp href align center div img src amp width height png icons svg jpg alt "
        "read documentation link contribution contributions contributing contributors donate "
        "sponsor sponsors links community cc4-by apache mit copyright rights reserved "
        "awesome thanks available maintained project projects releases release "
        "example examples".split()
    )
)


def content(lines):
    return [
        [n, s]
        for n, s in lines
        if s.count("|") < 4
        and s.count("∙") < 2
        and s.count("·") < 4
        and s.lower().count("nbsp") < 2
        and len(LANGUAGES.intersection(s.lower().split())) < 3
    ]


TOKEN = re.compile(r"[a-zа-яё][a-zа-яё0-9+.-]{2,30}|[一-鿿]{2,}", re.I)


def terms(lines):
    counts = Counter()
    for pos, (_, s) in enumerate(lines):
        for w in TOKEN.findall(s.lower()):
            w = w.strip(".-")
            if w in STOP or len(w) < 3:
                continue
            if "一" <= w[0] <= "鿿":
                counts.update(w[i : i + 2] for i in range(len(w) - 1))
            else:
                counts[w] += 2 if pos < 6 else 1
    return counts


def vectors(texts, reference=None):
    if reference is None:
        df = Counter()
        for words in texts.values():
            df.update(words.keys())
        n = len(texts)
    else:
        df, n = reference
    result = {}
    for i, words in texts.items():
        scores = {
            w: (1 + math.log(f)) * math.log((n + 1) / (df[w] + 0.5))
            for w, f in words.items()
            if df[w] > 1 and df[w] <= max(3, n * 0.12)
        }
        chosen = nlargest(36, scores, key=scores.get)
        vec = {
            int.from_bytes(blake2b(w.encode(), digest_size=3).digest()): scores[w] for w in chosen
        }
        norm = math.hypot(*vec.values())
        if norm:
            result[i] = {w: v / norm for w, v in vec.items()}
    return result


def neighbors(vec, k=12, threshold=0.14):
    postings = defaultdict(list)
    for i, v in vec.items():
        for w, s in v.items():
            postings[w].append((i, s))
    output = {}
    for i, v in vec.items():
        totals = defaultdict(float)
        for word, weight in v.items():
            for j, other in postings[word]:
                totals[j] += weight * other
        scores = [
            (round(sim, 5), -j) for j, sim in totals.items() if i != j and threshold <= sim < 0.985
        ]
        output[i] = [[-j, s] for s, j in nlargest(k, scores)]
    return output


def pairs(tasks):
    return [f"{a}/{b}" for a, b in combinations(sorted(tasks), 2) if tasks[a] != tasks[b]]


def stats(rows):
    author = [x for x in rows if x["status"] == "author"]
    extended = [x for x in rows if x["status"] in ("author", "synthetic")]

    def rates(items):
        total = len(items)
        tools = None
        tags = sum(x["tagAI"] for x in items)
        coverage = {}
        if any("analysisStatus" in x for x in items):
            coverage = dict(
                missing=sum(x.get("analysisStatus") in ("missing", "pending") for x in items),
                ambiguous=sum(x.get("reasonCode") == "ambiguous_ai" for x in items),
                analyzed=sum(x.get("analysisStatus") == "ok" for x in items),
                disputed=sum(x.get("analysisStatus") == "disputed" for x in items),
                failed=sum(
                    x.get("analysisStatus") in ("invalid", "http-error", "rate-limit", "uncertain")
                    for x in items
                ),
                comparedTags=sum(x["tagAI"] and x.get("analysisStatus") == "ok" for x in items),
            )
            if any("verifiedFields" in x for x in items):
                tools = items
                coverage["technical"] = sum(bool(x.get("technical")) for x in items)
                coverage["fields"] = dict(
                    Counter(
                        field
                        for x in items
                        for field in {k.split(".")[0] for k in x.get("verifiedFields", [])}
                    )
                )
                if any("roleOrigin" in x for x in items):
                    for field in ("automaticFields", "disputedFields"):
                        coverage[field] = dict(
                            Counter(
                                name
                                for x in items
                                for name in {k.split(".")[0] for k in x.get(field, [])}
                            )
                        )
            items = [x for x in items if x.get("analysisStatus") == "ok"]
        if tools is None:
            tools = items
        roles = Counter(x["role"] for x in items)
        return dict(
            n=total,
            **coverage,
            primary=roles["primary"],
            auxiliary=roles["auxiliary"],
            unknown=roles["unknown"],
            other=roles["other"],
            tags=tags,
            gained=sum(not x["tagAI"] and x["role"] == "primary" for x in items),
            lost=sum(x["tagAI"] and x["role"] == "other" for x in items),
            **{t: sum(t in x["tools"] for x in tools) for t in TOOLS},
            **{t + "Support": sum(x["tools"].get(t) == "support" for x in tools) for t in TOOLS},
            mentionsBoth=sum(len(x["tools"]) == 2 for x in tools),
            supportsBoth=sum(all(x["tools"].get(k) == "support" for k in TOOLS) for x in tools),
        )

    return dict(
        n=len(rows),
        sources=dict(Counter(r["status"] for r in rows)),
        languages=Counter(x["language"] or "—" for x in rows).most_common(),
        author=rates(author),
        extended=rates(extended),
        tagAI=sum(x["tagAI"] for x in rows),
        vectors=sum(x["vector"] for x in rows),
    )
