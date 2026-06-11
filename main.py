import warnings

try:
    from langchain_core._api.deprecation import LangChainPendingDeprecationWarning

    warnings.filterwarnings("ignore", category=LangChainPendingDeprecationWarning)
except Exception:
    # If langchain_core isn't available at import time, skip filtering.
    pass
    print("Warning: langchain_core not available. Skipping deprecation warning filter.")

from fastapi import FastAPI
from ds.graph.build import build_graph
from config.connection import init_db
from api.lead import router as lead_router
from api.agent import router as agent_router

app = FastAPI()
graph = build_graph()

init_db()
app.include_router(agent_router)
app.include_router(lead_router)


# hakimi@tazamun.com.sa
# hakimi@uop.edu.pk