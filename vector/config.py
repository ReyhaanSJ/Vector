"""Configuration loading for VECTOR.

Settings come from (lowest to highest priority):
  1. Built-in defaults
  2. ~/.vector/config.toml  (or the file in $VECTOR_CONFIG)
  3. Environment variables  (VECTOR_PROVIDER, VECTOR_MODEL, ...)
"""

from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path

HOME_DIR = Path(os.environ.get("VECTOR_HOME", Path.home() / ".vector"))

DEFAULT_CONFIG_TOML = """\
# VECTOR configuration. Every setting is optional.

# Who VECTOR is talking to.
user_name = "Boss"

# Which AI runs VECTOR:
#   "ollama"     free, runs on this computer
#   "openrouter" free cloud models (needs a free OPENROUTER_API_KEY)
#   "anthropic"  Claude, the smartest (needs a paid ANTHROPIC_API_KEY)
#   "auto"       Claude if its key is set, else OpenRouter if its key is set, else Ollama
provider = "auto"

# Leave empty for the default
# (Claude: claude-opus-5-5, Ollama: llama3.2, OpenRouter: "auto:free" = the best free
# model available right now). See the options with:  vector --models
# Change it any time with:  vector --set model=google/gemma-4-31b-it:free
model = ""

# Claude only: low | medium | high | xhigh | max. Low keeps replies snappy.
effort = "low"

# Ollama server address.
ollama_url = "http://localhost:11434"

# Ask before running actions that change things (shell commands, deleting/moving
# files, writing files). Strongly recommended to keep this on.
confirm_dangerous = true

# Seeing and controlling the screen (screenshots, mouse, keyboard):
#   "ask"    ask once per request (default)
#   "always" never ask
#   "never"  VECTOR can't see or control the screen
# Screenshots are sent to your AI provider (Anthropic or OpenRouter, not with local Ollama).
screen_access = "ask"

# Voice: say the wake word, then your request. No button needed.
wake_word = "vector"
speak_replies = true
# Read typed replies aloud too (the small speaker button under the mic in the summon bar).
read_aloud = false
# Start listening for the wake word as soon as the VECTOR app opens.
listen_on_start = true
# Offline speech-to-text model: tiny.en (fastest), base.en, small.en (most accurate).
whisper_model = "base.en"

# Keyboard shortcut that pops up the summon bar from anywhere.
hotkey = "ctrl+shift+space"
# Focus mode: while you have the summon bar open, the rest of the screen dims and can't be
# clicked until you press Esc (or the shortcut again).
focus_mode = true

# Check GitHub once a day for a new VECTOR version and offer it from the tray icon.
check_updates = true

# Extra folders to load your own skills from (*.py files using @tool).
skill_dirs = []
"""


DEFAULT_MODELS = {
    "anthropic": "claude-opus-5-5",
    "openrouter": "auto:free",
    "ollama": "llama3.2",
}


@dataclass
class Config:
    user_name: str = "Boss"
    provider: str = "auto"
    model: str = ""
    effort: str = "low"
    ollama_url: str = "http://localhost:11434"
    confirm_dangerous: bool = True
    screen_access: str = "ask"
    wake_word: str = "vector"
    speak_replies: bool = True
    read_aloud: bool = False
    listen_on_start: bool = True
    whisper_model: str = "base.en"
    hotkey: str = "ctrl+shift+space"
    focus_mode: bool = True
    phone_remote: bool = False  # VECTOR Remote: use VECTOR from your phone (/phone)
    check_updates: bool = True
    skill_dirs: list[str] = field(default_factory=list)

    def __post_init__(self):
        self.problems: list[str] = []  # settings VECTOR couldn't use (shown to the user)

    @property
    def home(self) -> Path:
        return HOME_DIR

    @property
    def resolved_provider(self) -> str:
        """The provider actually used: "auto" means Claude when a key is set, else Ollama."""
        provider = self.provider.lower().strip()
        if provider == "claude" or self.model.lower().startswith("claude-"):
            return "anthropic"  # a Claude model name always means Claude
        if provider == "auto":
            if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
                return "anthropic"
            if os.environ.get("OPENROUTER_API_KEY"):
                return "openrouter"
            return "ollama"
        return provider

    @property
    def resolved_model(self) -> str:
        if self.model:
            return self.model
        return DEFAULT_MODELS.get(self.resolved_provider, "claude-opus-5-5")


def config_path() -> Path:
    return Path(os.environ.get("VECTOR_CONFIG", HOME_DIR / "config.toml"))


class ConfigError(ValueError):
    """A setting with a value VECTOR can't use; the message says what's allowed."""


TRUE_WORDS = {"1", "true", "yes", "on"}
FALSE_WORDS = {"0", "false", "no", "off"}
# Settings that only take certain words.
CHOICES = {
    "provider": ("auto", "anthropic", "claude", "openrouter", "ollama"),
    "screen_access": ("ask", "always", "never"),
    "effort": ("", "low", "medium", "high", "xhigh", "max"),
}


def _coerce(value: str, current, key: str = "setting"):
    """Text (from --set or an environment variable) -> the setting's type. Raises ConfigError."""
    if isinstance(current, bool):
        word = value.strip().lower()
        if word in TRUE_WORDS:
            return True
        if word in FALSE_WORDS:
            return False
        raise ConfigError(f"{key} must be true or false (not '{value}').")
    if isinstance(current, list):
        return [v for v in value.split(os.pathsep) if v]
    return value


def check_value(key: str, value):
    """Return the value if VECTOR can use it for this setting; raise ConfigError if not."""
    default = getattr(Config(), key)
    if isinstance(default, bool):
        if not isinstance(value, bool):
            raise ConfigError(f"{key} must be true or false (not {value!r}).")
        return value
    if isinstance(default, list):
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise ConfigError(f"{key} must be a list of folder names, like [\"C:/my skills\"].")
        return value
    if not isinstance(value, str):
        raise ConfigError(f"{key} must be text in quotes, like {key} = \"{default}\" (not {value!r}).")
    if key in CHOICES and value.strip().lower() not in CHOICES[key]:
        allowed = ", ".join(c or '"" (default)' for c in CHOICES[key])
        raise ConfigError(f"{key} can be {allowed} (not '{value}').")
    if key == "hotkey":
        from vector.hotkey import HotkeyError, parse_hotkey

        try:
            parse_hotkey(value)
        except HotkeyError as exc:
            raise ConfigError(f"hotkey '{value}' won't work: {exc}. Example: ctrl+shift+space") from exc
    return value


def load_config(path: Path | None = None) -> Config:
    from vector.macos import load_keys

    load_keys()  # macOS: API keys saved by the installer live in the Keychain
    cfg = Config()
    path = path or config_path()
    if path.exists():
        try:
            with path.open("rb") as fh:
                data = tomllib.load(fh)
        except (tomllib.TOMLDecodeError, OSError, UnicodeDecodeError) as exc:
            # One typo shouldn't stop VECTOR from opening: use the standard settings and say so.
            data = {}
            cfg.problems.append(f"Your settings file has a mistake ({exc}), so VECTOR is using its "
                                f"standard settings. Fix or delete it: {path}")
        known = {f.name for f in fields(Config)}
        for key, value in data.items():
            if key not in known:
                continue
            try:
                setattr(cfg, key, check_value(key, value))
            except ConfigError as exc:
                cfg.problems.append(f"{exc} Using the standard value instead. ({path})")
    for f in fields(Config):
        env = os.environ.get(f"VECTOR_{f.name.upper()}")
        if env is not None:
            try:
                setattr(cfg, f.name, check_value(f.name, _coerce(env, getattr(cfg, f.name), f.name)))
            except ConfigError as exc:
                cfg.problems.append(f"VECTOR_{f.name.upper()}: {exc}")
    return cfg


def write_default_config(path: Path | None = None, overwrite: bool = False) -> Path:
    path = path or config_path()
    if path.exists() and not overwrite:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(DEFAULT_CONFIG_TOML, encoding="utf-8")
    return path


def set_config_value(key: str, value: str, path: Path | None = None) -> Path:
    """Change one setting in the config file, keeping the comments around it."""
    known = {f.name: f for f in fields(Config)}
    if key not in known:
        raise KeyError(f"Unknown setting '{key}'. Settings: {', '.join(known)}")
    default = getattr(Config(), key)
    parsed = check_value(key, _coerce(value, default, key))
    if isinstance(parsed, bool):
        literal = "true" if parsed else "false"
    elif isinstance(parsed, list):
        literal = "[" + ", ".join(_toml_str(v) for v in parsed) + "]"
    else:
        literal = _toml_str(str(parsed))
    path = write_default_config(path)
    lines = path.read_text(encoding="utf-8").splitlines()
    pattern = re.compile(rf"^\s*{re.escape(key)}\s*=")
    for i, line in enumerate(lines):
        if pattern.match(line):
            lines[i] = f"{key} = {literal}"
            break
    else:
        lines.append(f"{key} = {literal}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _toml_str(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def describe_model(provider: str, model: str) -> str:
    """Friendly name for the footer and terminal: 'claude-haiku-5-5' -> 'Claude Haiku 5.5'."""
    if provider == "anthropic" and model.startswith("claude-"):
        parts = model.split("-")[1:]
        words = [p.capitalize() for p in parts if not p.isdigit()]
        numbers = [p for p in parts if p.isdigit()]
        return " ".join(["Claude", *words]) + (" " + ".".join(numbers) if numbers else "")
    if model == "auto:free":
        return "Free cloud AI (auto)"
    name = model.split("/")[-1].removesuffix(":free")
    where = {"ollama": "local", "openrouter": "free cloud"}.get(provider)
    return f"{name} ({where})" if where else name
