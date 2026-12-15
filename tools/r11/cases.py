"""Public minimal position tests. Expectations never enter provider requests."""

CASES = [
    ("Python library for machine learning.", "primary"),
    ("Локальный редактор фотографий для Linux с поддержкой слоёв.", "other"),
    ("A lossless audio compressor written in Rust.", "other"),
    ("Terminal emulator. Optional AI assistant explains commands.", "auxiliary"),
    ("Browser extension whose only function is LLM translation of web pages.", "primary"),
    ("SQLite backup utility. Contributors may use Claude Code to write tests.", "other"),
    ("A benchmark comparing Claude Code and Codex on coding tasks.", "primary"),
    ("Local calendar with offline reminders.", "other"),
    ("Coming soon.", "unknown"),
    ("本地 Markdown 笔记编辑器，支持离线同步。", "other"),
]
