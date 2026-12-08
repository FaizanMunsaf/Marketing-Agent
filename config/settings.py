"""All runtime settings, read from environment variables (or a local .env file).

See .env.example for the full list. Module-level aliases at the bottom keep the
older import style (`from config.settings import db_url`) working.
"""
from functools import lru_cache

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

load_dotenv()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- storage ---------------------------------------------------------
    database_url: str = "sqlite:///./agent.db"
    checkpoint_db: str = "checkpoints.sqlite"  # LangGraph run state (resumable runs)

    # --- LLM (Ollama is the default and only implemented provider) -------
    current_llm: str = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model_name: str = "qwen3:4b"  # planner, lead extraction, scoring
    ollama_email_model_name: str = "llama3.2:latest"  # cold-email drafting
    ollama_temperature: float = 0.8

    # --- search / scraping ------------------------------------------------
    serp_api_key: str | None = None
    serp_api_endpoint: str = "https://serpapi.com/search"
    serp_engine: str = "google"
    scraper_backend: str = "auto"  # auto | playwright | httpx
    scrape_max_chars: int = 12000  # cleaned page text passed to the LLM

    # --- email -------------------------------------------------------------
    resend_api_key: str | None = None
    email_from: str = "AI Agent <onboarding@resend.dev>"
    send_emails_enabled: bool = False  # False = dry run: nothing leaves the machine
    email_redirect_to: str | None = None  # if set, real sends go here instead (testing)

    # --- MCP ---------------------------------------------------------------
    # The agent connects to the tool server over streamable HTTP when
    # MCP_SERVER_URL is set, otherwise it starts the server itself over stdio.
    mcp_server_url: str | None = None
    mcp_server_command: str | None = None  # default: current python interpreter
    mcp_server_args: str = "-m mcp_server.server --transport stdio"
    mcp_server_host: str = "127.0.0.1"
    mcp_server_port: int = 8001
    mcp_connect_attempts: int = 10  # API startup waits for the tool server
    mcp_connect_delay: float = 2.0

    # --- orchestration -------------------------------------------------------
    lead_score_threshold: int = 70  # below this, no email is drafted
    max_leads_per_run: int = 5
    max_tool_retries: int = 2  # extra attempts after the first failure
    tool_retry_backoff: float = 0.5  # seconds, doubled each retry
    require_approval: bool = True  # pause before sending for a human decision
    max_graph_steps: int = 100


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

# Backwards-compatible aliases used by older modules.
api_key = settings.resend_api_key
db_url = settings.database_url
SERP_API_KEY = settings.serp_api_key
SERP_API_ENDPOINT = settings.serp_api_endpoint
SERP_ENGINE = settings.serp_engine
current_llm = settings.current_llm
