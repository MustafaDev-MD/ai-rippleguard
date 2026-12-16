import os
from dotenv import load_dotenv

load_dotenv(".env.local")
load_dotenv()

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg2://postgres:admin.123@localhost:5432/ai_rippleguard"
)
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
GENERATION_MODEL = os.getenv("RIPPLEGUARD_GENERATION_MODEL", "Qwen/Qwen2.5-0.5B-Instruct")
EDGE_SIMILARITY_THRESHOLD = float(os.getenv("EDGE_SIMILARITY_THRESHOLD", "0.62"))
TRIGGER_SIMILARITY_THRESHOLD = float(os.getenv("TRIGGER_SIMILARITY_THRESHOLD", "0.50"))
MAX_RIPPLE_HOPS = int(os.getenv("MAX_RIPPLE_HOPS", "2"))
