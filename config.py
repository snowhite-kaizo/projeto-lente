import os
from dotenv import load_dotenv

# Carrega as variáveis de ambiente do arquivo .env
load_dotenv()

# Higienização da URL base da API do Groq (evita caminhos duplicados tipo /openai/v1/openai/v1)
os.environ.pop("GROQ_BASE_URL", None)

# ─────────────────────────────────────────────────────────────────────────────
# Projeto Lente — Configurações Centralizadas
# ─────────────────────────────────────────────────────────────────────────────

# Configurações do Servidor API (Ponte para Obsidian Copilot)
API_HOST: str = "127.0.0.1"
API_PORT: int = 8400
API_MODEL_NAME: str = "lente-hyperbolic"

# Caminhos do banco de dados e chunks
from pathlib import Path
PROJECT_ROOT = Path(__file__).resolve().parent
DATA_DIR: str = str(PROJECT_ROOT / "data")
CHUNKS_DIR: str = str(PROJECT_ROOT / "data" / "chunks")
INDEX_DB: str = str(PROJECT_ROOT / "data" / "index.db")
VAULT_PATH: str = os.getenv("VAULT_PATH", "/home/ottavio8/Desktop/estudos")


# Modelos LLM
GROQ_MODEL: str = "llama-3.3-70b-versatile"
LOCAL_MODEL: str = "llama3"

