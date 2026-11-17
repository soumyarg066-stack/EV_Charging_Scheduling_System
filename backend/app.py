import os

from engines.engine4_se_web import create_app as create_engine_app

def create_app():
    """Keep the original backend entry point while using Engine 4's factory."""
    return create_engine_app()

if __name__ == "__main__":
    app = create_app()
    host = os.getenv("FLASK_HOST", "127.0.0.1")
    port = int(os.getenv("PORT", 5000))
    print(f"Starting EV Charging Scheduling System on http://{host}:{port}")
    app.run(host=host, port=port, debug=app.config["DEBUG"])
