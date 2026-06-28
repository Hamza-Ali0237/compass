"""Application settings, loaded from the environment.

We keep configuration in one place so the rest of the app never reads
os.environ directly. Sensitive values stay in .env (see .env.example).
"""

import os

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

# Load .env into the environment first, so both the COMPASS_ prefixed
# settings below and the conventional GROQ_API_KEY are available.
load_dotenv()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="COMPASS_", extra="ignore")

    # Origins allowed to call the API, comma separated.
    cors_origins: str = "http://localhost:3000"

    # Models.
    llm_model: str = "openai/gpt-oss-120b"
    embedding_model: str = "BAAI/bge-small-en-v1.5"

    # Retrieval.
    top_k: int = 5
    # Cosine similarity floor. Below this we treat retrieval as a miss
    # and answer "we don't know" without calling the LLM. Tuned for
    # bge-small, where unrelated text floors around 0.4 and relevant
    # text sits above 0.6.
    score_threshold: float = 0.45

    # Chunking. Sizes are in characters.
    chunk_size: int = 2000
    chunk_overlap: int = 300

    # Where Chroma persists its data.
    vector_dir: str = "./.chroma"
    collection_name: str = "compass"

    # Groq API key, read from GROQ_API_KEY (the name Groq documents).
    groq_api_key: str = os.environ.get("GROQ_API_KEY", "")

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]


settings = Settings()
