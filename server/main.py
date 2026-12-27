"""The local server and its API routes."""

import uvicorn
from fastapi import FastAPI
from starlette.middleware.trustedhost import TrustedHostMiddleware

from server import config

# FastAPI can send request details and errors to another computer if certain
# environment variables are set. CV text must stay here, so all of it is off.
TELEMETRY_OFF = {
    "tracing": False,
    "metrics": False,
    "logs": False,
    "operation_spans": False,
    "auto_configure": False,
}

# The built-in docs pages load files from the internet, so they are off too.
app = FastAPI(
    title="CV Scorer",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    telemetry=TELEMETRY_OFF,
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


if __name__ == "__main__":
    uvicorn.run(app, host=config.HOST, port=config.PORT)
