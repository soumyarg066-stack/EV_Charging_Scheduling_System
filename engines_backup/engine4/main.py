"""Run the existing Flask application and its live monitoring APIs."""

import argparse
import os

from engines.engine4_se_web import create_app


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Run the EV charging application and monitoring APIs."
    )
    parser.add_argument(
        "--host",
        default=os.getenv("FLASK_HOST", "127.0.0.1"),
        help="Interface to bind (default: FLASK_HOST or 127.0.0.1).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.getenv("PORT", "5000")),
        help="Port to bind (default: PORT or 5000).",
    )
    arguments = parser.parse_args(argv)
    app = create_app()
    app.run(
        host=arguments.host,
        port=arguments.port,
        debug=app.config["DEBUG"],
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
