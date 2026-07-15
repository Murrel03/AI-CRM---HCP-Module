import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    """Central place for all environment-driven configuration.

    Model choice note (checked against Groq's live docs on 2026-07-13):
    The assignment brief specifies `gemma2-9b-it` as mandatory, but Groq
    fully shut this model down on 2025-10-08 (see
    https://console.groq.com/docs/deprecations) — it is no longer callable
    at all, regardless of API key. `llama-3.3-70b-versatile` (the brief's
    "for context" suggestion) is still live today but is *also* now
    scheduled for shutdown on 2026-08-16.

    Defaults below use Groq's current production, non-deprecated models
    instead (openai/gpt-oss-20b / openai/gpt-oss-120b) so the app keeps
    working past the brief's own suggested models' shutdown dates. Both
    are overridable via env vars below if you're specifically asked to
    demonstrate the brief's named models before they're fully retired.
    """

    # Groq-hosted LLM. See the module docstring above for why these differ
    # from the brief's originally-named models.
    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
    GROQ_MODEL_FAST: str = os.getenv("GROQ_MODEL_FAST", "openai/gpt-oss-20b")
    GROQ_MODEL_REASONING: str = os.getenv("GROQ_MODEL_REASONING", "openai/gpt-oss-120b")

    # Works with either MySQL or Postgres — just change the URL scheme.
    # Postgres example: postgresql+psycopg2://user:pass@localhost:5432/hcp_crm
    # MySQL example:    mysql+pymysql://user:pass@localhost:3306/hcp_crm
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./hcp_crm.db")


settings = Settings()
