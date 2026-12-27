"""The local server and its API routes."""

from typing import Annotated

import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from server import config
from server.detect import Detection, detect
from server.extract import Extraction, ExtractError, extract

# FastAPI can send request details and errors to another computer if certain
# environment variables are set. CV text must stay here, so all of it is off.
TELEMETRY_OFF = {
    "tracing": False,
    "metrics": False,
    "logs": False,
    "operation_spans": False,
    "auto_configure": False,
}


def refuse_other_websites(origin: Annotated[str | None, Header()] = None) -> None:
    """Stop a website open in the browser from using this server."""
    if origin is not None and origin not in config.ALLOWED_ORIGINS:
        raise HTTPException(403, "This website is not allowed to use CV Scorer.")


# The built-in docs pages load files from the internet, so they are off too.
app = FastAPI(
    title="CV Scorer",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    telemetry=TELEMETRY_OFF,
    dependencies=[Depends(refuse_other_websites)],
)

app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=config.ALLOWED_HOSTS,
    www_redirect=False,
)


@app.get("/health")
def health() -> dict[str, str]:
    """Report which parts of the tool are available."""
    return {
        "server": "running",
        "grammar": "not set up",
        "ollama": "not set up",
    }


@app.post("/extract")
async def extract_file(request: Request) -> Extraction:
    """Return the text of a PDF or DOCX sent as the request body.

    The file is not sent as a web form, because FastAPI writes large form files
    to the disk.
    """
    data = await _read_body(request, config.MAX_UPLOAD_BYTES)
    try:
        return await run_in_threadpool(extract, data)
    except ExtractError as error:
        raise HTTPException(error.status, error.message) from None


class DetectInput(BaseModel):
    text: str


@app.post("/detect")
async def detect_cv(request: Request) -> Detection:
    """Say whether the text, sent as {"text": "..."}, looks like a CV."""
    data = await _read_body(request, config.MAX_TEXT_BYTES)
    try:
        text = DetectInput.model_validate_json(data).text
    except ValidationError:
        # The original error quotes what was sent, which could be a CV.
        raise HTTPException(422, 'Send the text as {"text": "..."}.') from None
    return await run_in_threadpool(detect, text)


async def _read_body(request: Request, limit: int) -> bytes:
    """Read the request in memory, stopping as soon as it is too large."""
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit:
            raise HTTPException(
                413, f"This is too large. The limit is {limit // (1024 * 1024)} MB."
            )
    return bytes(body)


if __name__ == "__main__":
    uvicorn.run(app, host=config.HOST, port=config.PORT)
