from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse

from src.api.routes import router
from src.llm.ollama import OllamaUnavailableError
from src.vector_db.qdrant_client import VectorIndexUnavailableError, close_shared_client


CHAT_PAGE = Path(__file__).parent / "static" / "index.html"
OLLAMA_UNAVAILABLE_DETAIL = (
	"The local language model service (Ollama) is unavailable. Start Ollama and try again."
)
VECTOR_INDEX_UNAVAILABLE_DETAIL = (
	"The local reference index is unavailable, possibly because an indexing script is "
	"using it. Try again when indexing has finished."
)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
	yield
	close_shared_client()


app = FastAPI(
	title="Dexian Medical Doctor",
	description="Local, source-grounded medical guideline chat prototype.",
	lifespan=lifespan,
)
app.include_router(router)


@app.exception_handler(OllamaUnavailableError)
async def ollama_unavailable(_request: Request, _exc: OllamaUnavailableError) -> JSONResponse:
	return JSONResponse(status_code=503, content={"detail": OLLAMA_UNAVAILABLE_DETAIL})


@app.exception_handler(VectorIndexUnavailableError)
async def vector_index_unavailable(
	_request: Request,
	_exc: VectorIndexUnavailableError,
) -> JSONResponse:
	return JSONResponse(status_code=503, content={"detail": VECTOR_INDEX_UNAVAILABLE_DETAIL})


@app.get("/", include_in_schema=False)
def chat_page() -> FileResponse:
	return FileResponse(CHAT_PAGE)
