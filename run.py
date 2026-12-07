#!/usr/bin/env python3
"""Production CLI entrypoint for AgentShield Proxy."""

from __future__ import annotations

import signal
import sys

from agentshield import __version__
from agentshield import logging_util as log
from agentshield.config import Settings
from agentshield.server import create_server


def main() -> None:
    settings = Settings.from_env()
    server, app = create_server(settings)

    def _shutdown(signum: int, _frame: object) -> None:
        log.info("Shutting down AgentShield Proxy", signal=signum)
        server.shutdown()
        app.close()
        sys.exit(0)

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    log.info(
        "AgentShield Proxy started",
        version=__version__,
        listen=f"http://{settings.host}:{settings.port}",
        db=settings.db_path,
        upstream=settings.openai_upstream_url,
        mock_mode=settings.enable_mock_upstream,
        polar_enabled=bool(settings.polar_organization_id),
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        app.close()


if __name__ == "__main__":
    main()
