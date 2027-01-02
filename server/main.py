"""The local server and its API routes."""

from threading import Thread
from typing import Annotated, TypeVar

import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import RedirectResponse
from starlette.staticfiles import StaticFiles

from server import config, grammar, history, meaning, openings, rewrite
from server.detect import Detection, detect
from server.extract import Extraction, ExtractError, extract
from server.job_link import Job, LinkError, read_job_link, read_job_page
from server.score import Score, ScoreError, score

Input = TypeVar("Input", bound=BaseModel)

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


class PanelFiles(StaticFiles):
    """The page's files. Browsers must check for a new version after an update."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


app.mount("/panel", PanelFiles(directory=config.PANEL_PATH, html=True))
app.mount("/word", PanelFiles(directory=config.WORD_PATH, html=True))


@app.get("/")
def home() -> RedirectResponse:
    return RedirectResponse("/panel/")


@app.get("/health")
def health() -> dict[str, str]:
    """Report which parts of the tool are available."""
    return {
        "server": "running",
        "version": config.VERSION,
        "grammar": grammar.languagetool.status(),
        "ollama": rewrite.status(),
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


class ScoreInput(BaseModel):
    cv_text: str = Field(max_length=config.MAX_SCORE_CHARACTERS)
    job_description: str = Field("", max_length=config.MAX_SCORE_CHARACTERS)
    profile: str | None = None
    layout_warnings: list[str] | None = None
    layout_messages: dict[str, str] | None = None
    country: str | None = None  # an ISO code from the list in /score
    has_picture: bool | None = None


@app.post("/detect")
async def detect_cv(request: Request) -> Detection:
    """Say whether the text, sent as {"text": "..."}, looks like a CV."""
    sent = await _read_json(request, DetectInput)
    return await run_in_threadpool(detect, sent.text)


@app.post("/score")
async def score_cv(request: Request) -> Score:
    """Score a CV against a job description, or against a profile without one.

    The layout warnings are the codes returned by /extract, and the layout
    messages are its messages by code. A country adds its custom to the score.
    """
    sent = await _read_json(request, ScoreInput)
    try:
        return await run_in_threadpool(
            score,
            sent.cv_text,
            sent.job_description,
            sent.profile,
            sent.layout_warnings,
            sent.layout_messages,
            sent.country,
            sent.has_picture,
        )
    except ScoreError as error:
        raise HTTPException(422, str(error)) from None


class RewriteInput(BaseModel):
    bullet: str = Field(max_length=config.MAX_BULLET_CHARACTERS)
    job_description: str = Field("", max_length=config.MAX_SCORE_CHARACTERS)


@app.post("/rewrite")
async def rewrite_bullet(request: Request) -> rewrite.Rewrite:
    """Suggest a better wording for one bullet."""
    sent = await _read_json(request, RewriteInput)
    try:
        return await run_in_threadpool(rewrite.improve, sent.bullet, sent.job_description)
    except rewrite.Unavailable as error:
        raise HTTPException(503, str(error)) from None


class VerbsInput(BaseModel):
    bullets: list[str] = Field(max_length=config.MAX_BULLETS)  # all of them, to avoid verbs already used
    numbers: list[int] = Field(max_length=config.MAX_BULLETS)  # those to offer verbs for, from 0


@app.post("/verbs")
async def other_verbs(request: Request) -> list[openings.Choice]:
    """Offer other verbs for the start of some bullets. This needs no language model."""
    sent = await _read_json(request, VerbsInput)
    return await run_in_threadpool(openings.suggest, sent.bullets, sent.numbers)


class JobLinkInput(BaseModel):
    # Anything else is refused, so a CV can never be sent along by mistake.
    model_config = ConfigDict(extra="forbid")
    url: str = Field(max_length=config.MAX_LINK_CHARACTERS)


@app.post("/job-link")
async def job_link(request: Request) -> Job:
    """Open one public web page, and return the job description in it.

    This is the only route that uses the internet.
    """
    sent = await _read_json(request, JobLinkInput)
    try:
        return await run_in_threadpool(read_job_link, sent.url)
    except LinkError as error:
        raise HTTPException(422, str(error)) from None


class JobPageInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    html: str


@app.post("/job-page")
async def job_page(request: Request) -> Job:
    """Return the job description in a page that the extension read. This opens nothing."""
    sent = await _read_json(request, JobPageInput, config.MAX_PAGE_BYTES)
    try:
        return await run_in_threadpool(read_job_page, sent.html)
    except LinkError as error:
        raise HTTPException(422, str(error)) from None


class HistoryInput(BaseModel):
    # Anything else is refused, so a CV can never be saved by mistake.
    model_config = ConfigDict(extra="forbid")
    cv: str = Field(max_length=config.MAX_NAME_CHARACTERS)  # the name of the file
    profile: str = Field(max_length=config.MAX_NAME_CHARACTERS)
    country: str = Field("", max_length=config.MAX_NAME_CHARACTERS)
    job: str = Field("", max_length=config.MAX_NAME_CHARACTERS)  # its title
    cv_score: int = Field(ge=0, le=100)
    job_score: int | None = Field(None, ge=0, le=100)


class History(BaseModel):
    path: str
    checks: list[history.Check]


@app.post("/history")
async def add_to_history(request: Request) -> History:
    """Save one score, without the CV, and return the scores so far."""
    sent = await _read_json(request, HistoryInput)
    try:
        checks = await run_in_threadpool(history.add, **sent.model_dump())
    except history.HistoryError as error:
        raise HTTPException(503, str(error)) from None
    return History(path=str(config.HISTORY_PATH), checks=checks[-config.MAX_HISTORY :])


async def _read_json(request: Request, model: type[Input], limit: int = config.MAX_TEXT_BYTES) -> Input:
    data = await _read_body(request, limit)
    try:
        return model.model_validate_json(data)
    except ValidationError as error:
        # The full error quotes what was sent, which could be a CV.
        problems = error.errors(include_input=False, include_url=False, include_context=False)
        if any(problem["type"] == "string_too_long" for problem in problems):
            raise HTTPException(413, "This text is too long.") from None
        fields = ", ".join(model.model_fields)
        raise HTTPException(422, f"Send JSON with these fields: {fields}.") from None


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


def serve_word(log_level: str) -> None:
    """Run the same server on the secure address that Word needs."""
    uvicorn.run(
        app,
        host=config.HOST,
        port=config.WORD_PORT,
        ssl_certfile=config.CERTIFICATE_PATH,
        ssl_keyfile=config.CERTIFICATE_KEY_PATH,
        log_level=log_level,
    )


def main(log_level: str = "info") -> None:
    # These take several seconds to load, so start before they are needed.
    for load in (meaning.is_available, grammar.languagetool.start, rewrite.ollama.start):
        Thread(target=load, daemon=True).start()
    if config.CERTIFICATE_PATH.exists():
        Thread(target=serve_word, args=[log_level], daemon=True).start()
    uvicorn.run(app, host=config.HOST, port=config.PORT, log_level=log_level)


if __name__ == "__main__":
    main()
