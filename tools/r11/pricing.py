"""One private host ledger across restarts, worktrees, UTC dates and stages."""

import json
import os
import sqlite3
import threading
import time
from contextlib import closing
from decimal import Decimal
from pathlib import Path

import httpx
from tools.r11 import router
from tools.r11.acquire import now, save
from tools.r11.credential import load_private_key
from tools.r11.reading import tokenizers

CONFIG = dict(
    analysis="qwen/qwen3-30b-a3b-instruct-2507",
    embedding="qwen/qwen3-embedding-8b",
    providers=dict(analysis="siliconflow", embedding="deepinfra"),
    # micro-RUB per token. For embeddings bound all available routes.
    rates=dict(analysis=[11, 36], embedding=[5, 0]),
    pilot_rub=50,
    initial_rub=1000,
    daily_rub=1000,
    total_rub=1000,
    automatic_rub=1000,
    regular_rub=0,
)
# Historical bindings include CONFIG verbatim. It is now replay-only.
FLASH = dict(
    CONFIG,
    analysis="deepseek/deepseek-v4-flash",
    providers=dict(analysis="deepinfra", embedding="deepinfra"),
    rates=dict(analysis=[12, 24], embedding=[5, 0]),
    pilot_rub=100,
)
REVISED = dict(FLASH, pilot_rub=150, vectors_rub=50)
PRO = dict(
    REVISED,
    analysis="deepseek/deepseek-v4-pro-0813",
    providers=dict(analysis="relace", embedding="deepinfra"),
    rates=dict(analysis=[85, 310], embedding=[5, 0]),
)


def quote(op, body, count, rates):
    if op == "analysis":
        if body["model"] == PRO["analysis"]:
            from tools.r11.referee import OUTPUT

            if body.get("max_tokens") != OUTPUT:
                raise ValueError("unbounded Pro output")
        elif body["model"] == FLASH["analysis"]:
            from tools.r11.flash import OUTPUT
            from tools.r11.role import LIMIT
            from tools.r11.role import OUTPUT as ROLE_OUTPUT

            compact = (
                body.get("response_format", {}).get("json_schema", {}).get("name") == "role_only"
            )
            if body.get("max_tokens") != (ROLE_OUTPUT if compact else OUTPUT):
                raise ValueError("unbounded output")
            if (
                compact
                and count(json.dumps(body, ensure_ascii=False, separators=(",", ":"))) + 256 > LIMIT
            ):
                raise ValueError("unbounded role input")
        elif body.get("max_tokens") not in (router.LIMIT, 190, 470):
            raise ValueError("unbounded output")
        text = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
        n = count(text) + 256
        output = body["max_tokens"]
    else:
        n = sum(count(s) + 16 for s in body["input"])
        output = 0
    limit = 11_000 if body["model"] in (FLASH["analysis"], PRO["analysis"]) else 8192 - output
    if n > limit:
        raise ValueError("input too large")
    # Include framing, tokenizer differences, price movement and a rounding reserve.
    return n, (n * rates[0] * 110 + 99) // 100 + output * rates[1] + 1000


def rates(op, cfg, raw):
    if raw["id"] != cfg[op]:
        raise ValueError("different model")
    records = raw["endpoints"]
    chosen = [e for e in records if e["tag"] == cfg["providers"][op] and e["status"] == 0]
    if len(chosen) != 1:
        raise ValueError("route unavailable")
    required = {"response_format", "max_tokens", "temperature"}
    if cfg[op] != PRO["analysis"]:
        required.add("structured_outputs")
    if op == "analysis" and not required <= set(chosen[0]["supported_parameters"]):
        raise ValueError("unsupported schema")
    for e in records if op == "embedding" else chosen:
        units = {"prompt": "token", "completion": "token"}
        if op == "analysis" and cfg[op] in (FLASH["analysis"], PRO["analysis"]):
            units["input_cache_read"] = "token"
            cached = Decimal(str(e["pricing"]["input_cache_read"]))
            if not cached.is_finite() or not 0 <= cached <= Decimal(str(e["pricing"]["prompt"])):
                raise ValueError("unverified cache tariff")
            if "reasoning" not in e["supported_parameters"] or e["context_length"] < 12500:
                raise ValueError("unsupported route")
        if (
            e["variable_pricings"]
            or e["pricing_units"] != units
            or (
                set(e["pricing"]) != set(units)
                or e["context_length"] < 8192
                or (op == "analysis" and e["max_completion_tokens"] < router.LIMIT)
            )
        ):
            raise ValueError("unverified tariff")
        for field, ceiling in zip(("prompt", "completion"), cfg["rates"][op], strict=True):
            value = Decimal(str(e["pricing"][field])) * 1000000
            if not value.is_finite() or not 0 <= value <= ceiling or (ceiling and not value):
                raise ValueError("tariff outside reviewed range")
    return chosen[0]["pricing"]


class Policy:
    def __init__(self, root, *, flash=False, revised=False, pro=False):
        revised = revised or pro
        flash = flash or revised
        self.home = Path.home() / ".local/state/github-radar/r111"
        self.home.mkdir(mode=0o700, parents=True, exist_ok=True)
        if (
            self.home.is_symlink()
            or self.home.stat().st_mode & 0o077
            or self.home.stat().st_uid != os.getuid()
        ):
            raise ValueError("private state required")
        p = self.home / "limits.json"
        if not p.exists():
            with p.open("x") as f:
                json.dump(CONFIG, f)
        if json.loads(p.read_bytes()) != CONFIG or p.stat().st_mode & 0o077:
            raise ValueError("invalid private configuration")
        self.cfg = PRO if pro else REVISED if revised else FLASH if flash else CONFIG
        self.path = self.home / "charges.sqlite"
        if flash and (
            not self.path.is_file() or self.path.is_symlink() or self.path.stat().st_mode & 0o077
        ):
            raise ValueError("existing private ledger required")
        self.count = {} if pro else tokenizers(root / "models")
        if flash:
            from tools.r11.flash import tokenizer

            self.count["analysis"] = tokenizer(root / "models")
        self.expiry = 0
        self.lock = threading.Lock()
        self.approved = set()
        self.stage = "pilot"
        self._credential = None

    def credential(self):
        with self.lock:
            if self._credential is None:
                self._credential = load_private_key()
            return self._credential

    def refresh(self):
        if time.monotonic() < self.expiry:
            return
        prices = {}
        for op in ("embedding",) if self.stage == "vectors" else ("analysis", "embedding"):
            response = httpx.get(
                "https://routerai.ru/api/v1/models/" + self.cfg[op] + "/endpoints",
                timeout=20,
                trust_env=False,
            )
            response.raise_for_status()
            prices[op] = rates(op, self.cfg, response.json()["data"])
        save(self.home / "verified.json", dict(checked=now(), currency="RUB", prices=prices))
        self.expiry = time.monotonic() + 180

    def authorize(self, path, job, op, body, phase, config):
        if (
            path != self.path
            or job not in self.approved
            or phase != self.stage
            or self.cfg not in (FLASH, REVISED)
            or (phase == "vectors" and (op != "embedding" or self.cfg != REVISED))
            or {k: config[k] for k in self.cfg} != self.cfg
            or body["model"] != self.cfg[op]
            or body["provider"] != dict(only=[self.cfg["providers"][op]], allow_fallbacks=False)
        ):
            raise ValueError("unauthorized operation")
        with self.lock:
            self.refresh()
        return quote(op, body, self.count[op], self.cfg["rates"][op])[1]

    def settings(self, dimensions=0):
        return dict(**self.cfg, policy=self, dimensions=dimensions)

    def usage(self):
        if not self.path.exists():
            return []
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("""select phase,status,count(*),coalesce(sum(cost),0),
                sum(case when cost is null then held else 0 end) from charges
                group by phase,status""").fetchall()
