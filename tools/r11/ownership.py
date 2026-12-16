"""Source-only attribution. Preserve the subject and provenance of each local assertion."""

import re

from tools.r11.analysis import TOOLS
from tools.r11.reading import HEAD

VERSION = "subject-1"
DEV = re.compile(
    r"(?i)\b(?:contributors?|contributing|maintainers?|credits|thanks|acknowledg\w*|"
    r"agents\.md|developing with|developer workflow|porting help)\b|"
    r"(?:developed|built|written|coded|implemented) (?:with|using) "
    r"(?:the help of )?(?:ai\b|llms?\b|codex|claude|copilot)|"
    r"(?:^|/ )development(?: /|$)|auxilio de ia|鸣谢|致谢|贡献指南|контрибьют|благодарност|"
    r"(?:written|built|authored) by .{0,30}(?:agents?|llms?|claude|codex)|"
    r"developer (?:instructions|setup)|for local test generation|با کمک Claude"
)
PLAN = re.compile(
    r"(?i)\b(?:roadmap|todo|planned|planning|plan to|"
    r"will (?:add|support)|coming soon|not yet|future work)\b|计划|未来|即将|планиру|в планах"
)
NEG = re.compile(
    r"(?i)\b(?:not|no support|unsupported|cannot|"
    r"won't|never uses?|doesn't|don't|no ai|no llm)\b|不支持|不使用|не поддерж"
)
LIST = re.compile(
    r"(?i)showcase|sponsors?|alternatives|projects using|"
    r"used by|examples from|third.party (?:tools|products)|подборк|赞助|案例展示"
)
FOREIGN = re.compile(r"^\s*[-+*]\s+\**\[[^]]+\]\([^)]*\).{0,30}[-:–—]")
BENCH = re.compile(r"(?i)benchmark|comparison|сравнени|对比")
TOOL = r"(?:openai\s+)?(?:claude[ -]code|codex)"
COMPARE = re.compile(
    rf"(?i)(?:compar(?:e[sd]?|ing|ison)(?: of| between)?|benchmark(?:ing| of|s)?|"
    rf"evaluate[sd]?|сравнен\w*|对比)\s+(?:the )?{TOOL}|{TOOL}\s+(?:vs\.?|versus)\s+{TOOL}"
)
USE = re.compile(
    r"(?i)\b(?:supports?|compatib\w*|integrat\w*|installs?|plugins?|works? (?:in|with)|"
    r"run|invoke|launch|configure|connect|use|using|adapter|add.on|skills? for|"
    r"can review|reviewer (?:is|options)|installed)\b|поддерж|установ|支持|安装|接入"
)
COLUMNS = re.compile(r"(?i)supported|support|compatible|integration|поддержка|支持")
CUES = re.compile(
    r"(?i)\b(?:ai|ia|ml|llms?|copilot|gpt|claude|codex|inference|embeddings?|ocr|"
    r"agentic|rag|mcp|deep learning|machine learning|neural|artificial intelligence|ии)\b|"
    r"智能体|人工智能|大模型|手写识别|机器学习|認識|训练模型|инференс|нейросет"
)
# Match a relation between a goal and its subject, not a bag of topic words.
SUBJECT = re.compile(
    r"(?i)(?:\b(?:for|about|on|of|to (?:launch|run|manage)|apprendre|learn|train|"
    r"evaluate|teaching|para|sobre|для|по)\s+(?:the |l['’]|running |launching |"
    r"managing |working with |training |free.tier |open.source |building |coding )*"
    r"(?:ai\b|ia\b|machine learning|deep learning|artificial intelligence|llms?\b|"
    r"language models?|ии\b|ии-агент|нейросет|агентов ии))|"
    r"\b(?:ai|llm|machine learning|agentic|ии)[ -](?:agents?|training|inference|"
    r"research|papers|engineering|models?|course|curriculum|infrastructure|code review|"
    r"framework|benchmark|policy|translation|development|regulation|агент)\b|"
    r"(?:inference|training) (?:engine|server|framework) for|"
    r"(?:训练|运行|部署|评估|学习)(?:大模型|人工智能|智能体)|人工智能(?:课程|研究)|"
    r"inteligencia artificial|(?:only function|sole purpose).{0,35}(?:llm|ai)\b|"
    r"(?:tools?|plugin|skill|debugger|memory|infrastructure) for (?:claude code|"
    r"codex|coding agents?)|"
    r"(?:train|training|model|llm).{0,30}inference|inference (?:in|on|for|engine)|"
    r"(?:runs?|launch(?:es)?|manage[sd]?) (?:an? )?(?:ai|coding|llm) agent|"
    r"(?:读|整理|收集|研究|学习|用) ?AI (?:安全|论文|研究|读)|"
    r"ai (?:toolkit|safety|regulation|literacy)|(?:course|curriculum|research).{0,45}\bai\b|"
    r"(?:system|client|workflow|extension|protocol|server|gateway|skills?) (?:for|pour) "
    r"(?:claude code|codex|agents? ia|agent workflows|llms?)|"
    r"(?:enable[sd]?|let|allow[sd]?|help[sd]?) (?:your )?(?:ai|coding|llm) (?:agent|assistant)|"
    r"(?:generative ai|multi.agent system|agent harness|agentic framework|coding agent|"
    r"ai (?:data |coding |research )?agent|ai (?:operating system|that |for ))|"
    r"^(?:an? |your .{0,20}|the )?ai(?:[ -]powered| assistant)\b|"
    r"基于\s*ai\s*的|ai\s*(?:角色|助手|智能体)|ai가 (?:읽고|작성)|에이전트 스킬|"
    r"(?:本书|课程).{0,28}大模型.{0,22}(?:讲解|教学)|\b(?:claude code|codex) skill that\b|"
    r"基于.{0,16}(?:大模型|智能体)|(?:通用|桌面端)\s*Agent\s*产品|"
    r"(?:persistent |personal |own |private |conversational )ai (?:assistants?|agents?)|"
    r"(?:assistant|skill|tool|client|server|plugin|gateway) for (?:ai chat|ai coding|mcp)|"
    r"\b(?:ocr|language|vision.language|speech recognition) model\b|"
    r"(?:compare|find|rank|test).{0,48}(?:coding|language) models?\b|"
    r"(?:run|manag\w+|execute) (?:ai coding tasks|ai account pools)|"
    r"(?:claude code|codex) (?:usage limits|subagents)|"
    r"^(?:an? )?ai assistant (?:that|which|for)|"
    r"\b(?:mcp server|toolkit) (?:that )?(?:gives|lets|exposes|allows) .{0,42}"
    r"(?:llms?|claude|codex|ai agents?)"
)
EXTRA = re.compile(
    r"(?i)\b(?:optional(?:ly)?|built.in|also (?:offers|supports|includes)|with|"
    r"includes?|using|via|enable[sd]?|can use|integrat\w*|supports?|add.on)\s+"
    r"(?:an? |the |optional |built.in |local |coding )*(?:ai|llm|ml kit|copilot|"
    r"coding agent|gpt|chatgpt|claude code|codex)\b|(?:ai|llm)[ -](?:assistant|"
    r"summari[zs]\w*|suggestions?|autocomplet\w*|enrichment)|"
    r"可选.{0,14}(?:识别|助手|智能|AI)|手写识别|опциональн\w* (?:ии|помощник)|с ии-помощник|"
    r"(?:ships (?:a )?built.in|also (?:offers|includes)|also exposes) (?:an? )?mcp|"
    r"(?:connect|add) (?:an? )?ai agent as|(?:内置|加入了).{0,15}Agent"
)
FUNCTION = re.compile(
    r"(?i)assist|summari|explain|complet|generat|suggest|recogni|edit|translat|"
    r"diagnos|detect|chat|copilot|search|agent|integrat|review|inferenc|classif|"
    r"识别|助手|生成|翻译|распозна|чат|помощник|генерир|built.in mcp"
)
OWN = re.compile(
    r"(?i)\b(?:editor|emulator|terminal|client|notebook|manager|browser|player|"
    r"dashboard|tracker|calendar|library|database|compressor|toolkit|converter|"
    r"console|backup|organize|document(?:ation)?|workspace|collection|list|platform|"
    r"app|application|edit|manage|convert|store|sync|server|framework|software|"
    r"portfolio|utility|knowledge base|starter kit|set of tools|"
    r"редактор|инструмент|приложение)\b|编辑器|笔记|终端|输入法|看电影|听歌"
)
ACTION = re.compile(
    r"(?i)\b(?:is|are|for|to|provides?|supports?|uses?|runs?|builds?|"
    r"includes?|explains?|generates?|allows?|with|can|offers?|train|learn|"
    r"compare\w*|edit|convert|позволяет|для|поддерживает)\b|支持|提供|用于|可以"
)


def clean(s):
    return re.sub(r"<[^>]*>|\]\([^)]*\)|[*_\x60\[#]", "", s).strip(" -*#\t")


def scope(text, section=""):
    if re.search(
        r"(?i)\blicen[sc]e\b|set it up with|setup with|user documentation lives",
        section + " " + text,
    ):
        return "instructions"
    if re.search(
        r"(?i)\b(?:thanks|acknowledg\w*|credits)\b|鸣谢|致谢|благодарност", text + " " + section
    ):
        return "credits"
    if PLAN.search(text) or PLAN.search(section):
        return "plan"
    if NEG.search(text):
        return "negative"
    if (
        DEV.search(text)
        or DEV.search(section)
        and not re.search(
            r"(?i)^(?:this (?:product|project) is |an? |the )?(?:plugin|editor|tool|library) "
            r"(?:for|that|to) ",
            clean(text),
        )
    ):
        return "development"
    if (
        LIST.search(section)
        or FOREIGN.search(text)
        or re.search(
            r"(?i)generated by|created by|examples? of|"
            r"side.by.side comparison|read .{0,60}docs/|setup guide",
            text,
        )
    ):
        return "external"
    return "project"


def contextual(lines):
    headings = {}
    header = []
    for n, line in lines:
        if HEAD.search(line):
            level = len(line) - len(line.lstrip("#")) or 7
            headings = {i: v for i, v in headings.items() if i < level}
            headings[level] = clean(line)[:100]
        section = " / ".join(headings.values())
        cells = [clean(c) for c in line.strip().strip("|").split("|")]
        if len(cells) == 1:
            header = []
        elif not header and any(
            re.fullmatch(
                r"(?i)tool|client|reviewer|integration|model|supported|support|工具|支持", c
            )
            for c in cells
        ):
            header = cells
        yield n, line, section, cells, header


def clauses(s):
    return re.split(
        r"(?<=[.!?。；;])\s+|(?<=[。；])|\s+(?:but|while|whereas)\s+|"
        r",\s*(?=(?:not|no|without|built with)\b)|\s+and\s+(?=(?:does not|doesn't|will not)\b)",
        s,
        flags=re.I,
    )


def tools(lines):
    groups = {k: {} for k in TOOLS}
    for n, line, section, cells, header in contextual(lines):
        for name, rx in TOOLS.items():
            hit = rx.search(line)
            if not hit:
                continue
            found = groups[name]
            for piece in clauses(line):
                match = rx.search(piece)
                if not match:
                    continue
                start = max(0, match.start() - 112) if len(piece) > 360 else 0
                e = dict(line=n, quote=piece[start : start + 360].strip())
                local = clean(piece)
                compare = support = False
                if scope(cells[0] if len(cells) > 1 else piece, section) == "project":
                    if len(cells) > 1:
                        if header and len(header) == len(cells) and rx.search(cells[0]):
                            support = any(
                                COLUMNS.fullmatch(col)
                                and re.fullmatch(r"(?i)yes|supported|✓|✅|да|是", value)
                                for col, value in zip(header, cells, strict=True)
                            )
                            compare = bool(
                                BENCH.search(section)
                                and header[0].lower() in ("reviewer", "client", "tool", "model")
                            )
                    else:
                        compare = bool(COMPARE.search(local))
                        support = (
                            not compare
                            and bool(USE.search(local))
                            and not re.search(
                                r"(?i)generated by|created by|examples? of|side.by.side", local
                            )
                        )
                if compare:
                    found.setdefault("comparison", e)
                if support:
                    found.setdefault("support", e)
                if not (compare or support):
                    found.setdefault("mention", e)
    result = {}
    for name, found in groups.items():
        label = next((k for k in ("support", "comparison", "mention") if k in found), "absent")
        result[name] = dict(label=label, evidence=found.get(label), claims=found)
    return result


def informative(s):
    s = clean(s)
    return bool(
        len(re.findall(r"[^\W\d_]", s)) >= 6
        and (len(s.split()) >= 4 or re.search("[一-鿿ぁ-んァ-ン가-힣]", s) or OWN.search(s))
    )


def facts(lines, cited):
    """Keep offsets in sanitized source, including non-product counterevidence."""
    for n, line, section, cells, _ in contextual(lines):
        if (
            n not in cited
            and not CUES.search(line)
            and not EXTRA.search(line)
            and not SUBJECT.search(line)
        ):
            continue
        offset = 0
        for clause in clauses(line):
            start = line.find(clause, offset)
            offset = start + len(clause)
            s = clean(clause)
            if not s or (
                n not in cited and not (CUES.search(s) or EXTRA.search(s) or SUBJECT.search(s))
            ):
                continue
            subject = "external" if FOREIGN.search(line) else scope(clause, section)
            action = ACTION.search(s)
            relation = "context"
            if subject == "project":
                if COMPARE.search(s):
                    subject = "benchmark"
                    relation = "subject"
                elif len(cells) > 1:
                    subject = "external"
                elif (
                    EXTRA.search(s)
                    and FUNCTION.search(s)
                    and not re.search(r"(?i)^(an? )?ai assistant (that|for|which)\b", s)
                    and (
                        not SUBJECT.search(s)
                        or re.search(
                            r"(?i)(?:with (?:an? )?|optional |built.in )ai (?:coding )?agent", s
                        )
                    )
                ):
                    relation = "feature"
                    subject = "module"
                elif SUBJECT.search(s) and not re.search(
                    r"(?i)^(ai|llm|coding) agents?:|^ai safety$|^ai agents?$", s
                ):
                    relation = "subject"
                elif (
                    OWN.search(s)
                    and not CUES.search(s)
                    and informative(s)
                    and not line.startswith(("#", "!"))
                ):
                    relation = "independent"
                elif CUES.search(s) and FUNCTION.search(s):
                    relation = "possible"
            yield dict(
                line=n,
                start=start,
                end=offset,
                section=section,
                subject=subject,
                action=action[0] if action else None,
                object=s[action.end() :].strip()[:160] if action else s[:160],
                implemented=relation in ("feature", "independent"),
                relation=relation,
            )


def assess(lines, base, second=None):
    citations = {
        e["line"]
        for a in (base, second)
        if a
        for e in (a.get("purpose"), a.get("roleEvidence"))
        if e
    }
    intro = [
        n
        for n, s in lines
        if informative(s) and not s.lstrip().startswith(("<", "[", "!", "|", "#"))
    ][:4]
    found = list(facts(lines, citations | set(intro)))
    source = dict(lines)

    def evidence(f):
        return dict(line=f["line"], quote=source[f["line"]][f["start"] : f["end"]].strip()[:360])

    def first(rel, where):
        return next(
            (
                f
                for f in found
                if f["relation"] == rel and f["line"] in where and len(evidence(f)["quote"]) >= 2
            ),
            None,
        )

    goals = {a["purpose"]["line"] for a in (base, second) if a and a.get("purpose")}
    main = set(intro) | goals
    # A title or a markup tag can be the first reader's pointer. A separate
    # quoted assertion of purpose is stronger than that pointer.
    main.update(
        n
        for n in citations
        if re.search(
            r"(?i)\b(?:is|provides|offers|enables|designed for)\b|用于|旨在", clean(source[n])
        )
    )
    dedicated = first("subject", main)
    independent = first("independent", main)
    module = first("feature", source)
    if module and module["line"] in main and OWN.search(source[module["line"]]):
        independent = independent or module
    possible = first("possible", source)
    if second and second.get("fact"):
        detail = second["fact"]
        span = second["roleEvidence"]
        match = next(
            (
                x
                for x in found
                if x["line"] == span["line"]
                and x["subject"] in ("module", "project")
                and x["relation"] in ("possible", "feature")
                and all(detail[k] in evidence(x)["quote"] for k in ("action", "object"))
            ),
            None,
        )
        if match and detail["implemented"] and detail["owner"] == "module":
            module = match
    if dedicated and independent and module and dedicated["line"] != independent["line"]:
        # "An editor with an AI agent" describes the host. A later
        # description of that agent's own purpose is local to the module.
        host = clean(evidence(module)["quote"])
        if module["line"] in main and re.search(
            r"(?i)\b(?:editor|client|notebook|terminal|app|browser|workspace)\b"
            r".{0,32}\bwith (?:an? |optional |built.in )*(?:ai|llm|copilot)\b",
            host,
        ):
            dedicated = None
        elif (
            (
                dedicated["line"] not in goals
                and not re.search(
                    r"(?i)\bis (?:an? |the |open source )", clean(evidence(dedicated)["quote"])
                )
            )
            or independent["line"] in goals
            or re.search(
                r"(?i)standalone|without ai|offline|also (?:offers|supports)|optional|可选",
                clean(evidence(independent)["quote"]),
            )
        ):
            return "unknown", None, None, "unresolved_dependency", found
    if dedicated:
        return "primary", evidence(dedicated), evidence(dedicated), "ai_subject", found
    if independent and module:
        return (
            "auxiliary",
            evidence(independent),
            evidence(module),
            "independent_and_implemented",
            found,
        )
    if base and base["role"] == "other" and not module and not possible:
        # A specific purpose already quoted by the first reader is useful even
        # in languages the local relation patterns do not cover. Reject titles,
        # table rows and non-product clauses, and require a second pass if any
        # plausible operation remains unexplained elsewhere in the source.
        for e in (base["roleEvidence"], base["purpose"]):
            if not e:
                continue
            text = e["quote"]
            if (
                informative(text)
                and not CUES.search(text)
                and not text.startswith(("#", "|", "!"))
                and len(clean(text)) >= 18
                and not re.search(r"(?i)\bagents?\b", text)
                and any(
                    f["line"] == e["line"]
                    and f["subject"] == "project"
                    and clean(evidence(f)["quote"]) in clean(text)
                    for f in found
                )
            ):
                return "other", e, e, "independent_only", found
    if possible or module or dedicated:
        return "unknown", None, None, "unresolved_dependency", found
    if independent:
        return "other", evidence(independent), evidence(independent), "independent_only", found
    return "unknown", None, None, "unverified_purpose", found
