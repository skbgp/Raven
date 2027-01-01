"""Runtime configuration for Raven.

Everything is read from the environment (and an optional `.env` at the repo root).
Defaults target the project-local open-source Meko server started by `scripts/meko.sh`
(data folder `.meko-data/`, port 7777). Point MEKO_MCP_URL/MEKO_TOKEN at Meko Cloud
(https://mcp.mekodata.ai/mcp + an `mko_tkn_…` API key) to run the same code against Cloud.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
PKG_DIR = Path(__file__).resolve().parent
DATA_DIR = PKG_DIR / "data"
PLAYBOOK_DIR = DATA_DIR / "playbooks"
FRONTEND_DIST = ROOT / "frontend" / "dist"

DEFAULT_MCP_URL = "http://127.0.0.1:7777/mcp"
DEFAULT_LOCAL_TOKEN_FILE = ROOT / ".meko-data" / "client.token"

# Agents are addressed by name in Meko (agent_id), so every memory and trace says who wrote it.
AGENT_LOGIN = "raven-login"
AGENT_DEVICE = "raven-device"
AGENT_SUPPORT = "raven-support"
AGENT_TRANSACTION = "raven-transaction"
AGENT_CURATOR = "raven-curator"
AGENT_ARCHIVE = "raven-archive"
AGENT_COPILOT = "raven-copilot"

CHANNEL_AGENTS = (AGENT_LOGIN, AGENT_DEVICE, AGENT_SUPPORT)


def _load_dotenv(path: Path = ROOT / ".env") -> None:
    """Minimal .env loader (KEY=VALUE lines); existing env vars win."""
    if not path.is_file():
        return
    try:
        for raw in path.read_text().splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k and k not in os.environ:
                os.environ[k] = v
    except OSError:
        pass


_load_dotenv()

SIGNALS_DATAPACK = os.environ.get("RAVEN_SIGNALS_DATAPACK", "raven-signals")
INTEL_DATAPACK = os.environ.get("RAVEN_INTEL_DATAPACK", "raven-intel")


def is_local_endpoint(url: str) -> bool:
    endpoint = urlsplit(url)
    return endpoint.scheme in {"http", "https"} and endpoint.hostname in {
        "127.0.0.1", "localhost", "::1"
    }



def _env_bool(name: str, default: bool) -> bool:
    v = os.environ.get(name)
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")


@dataclass
class Settings:
    root: Path = ROOT
    mcp_url: str = field(default_factory=lambda: os.environ.get("MEKO_MCP_URL", DEFAULT_MCP_URL))
    mcp_token: str = ""
    user_agent: str = "raven-console/0.1 (meko-mcp-installer/1.0)"
    signals_datapack: str = SIGNALS_DATAPACK
    intel_datapack: str = INTEL_DATAPACK
    run_dir: Path = field(default_factory=lambda: Path(os.environ.get("RAVEN_HOME", ROOT / ".raven")))
    llm_provider: str = field(default_factory=lambda: os.environ.get("RAVEN_LLM_PROVIDER", "template"))
    llm_model: str = field(default_factory=lambda: os.environ.get("RAVEN_LLM_MODEL", ""))
    claude_cmd: str = field(default_factory=lambda: os.environ.get("RAVEN_CLAUDE_CMD", "claude"))
    openai_base_url: str = field(
        default_factory=lambda: os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
    )
    openai_api_key: str = field(default_factory=lambda: os.environ.get("OPENAI_API_KEY", ""))
    openai_model: str = field(default_factory=lambda: os.environ.get("RAVEN_OPENAI_MODEL", "gpt-4o-mini"))
    enable_llm: bool = field(default_factory=lambda: _env_bool("RAVEN_ENABLE_LLM", True))

    def resolve_token(self) -> str:
        """Use the explicit override or the credentials for this endpoint's mode."""
        token = os.environ.get("MEKO_TOKEN", "").strip()
        if token:
            return token
        if not self.mcp_is_local:
            return (os.environ.get("MEKO_API_KEY") or os.environ.get("MEKO_PAT") or "").strip()
        try:
            return DEFAULT_LOCAL_TOKEN_FILE.read_text().strip()
        except OSError:
            return ""

    @property
    def mcp_is_local(self) -> bool:
        return is_local_endpoint(self.mcp_url)

    def ensure_run_dir(self) -> Path:
        self.run_dir.mkdir(parents=True, exist_ok=True)
        return self.run_dir


def load_settings() -> Settings:
    s = Settings()
    s.mcp_token = s.resolve_token()
    return s
