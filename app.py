"""StockUp entry point. Run with:  python app.py"""
from flask import Flask
from config import Config
from backend.models import close_db
from backend.routes import pages, api_bp
from backend.auth import auth_bp
from backend.analytics import analytics_bp
from backend.ai_prediction import ai_bp
from backend.inventory import inventory_bp


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    app.teardown_appcontext(close_db)
    app.register_blueprint(pages)
    app.register_blueprint(auth_bp, url_prefix="/api/auth")
    app.register_blueprint(inventory_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(analytics_bp)
    app.register_blueprint(ai_bp)
    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=app.config["DEBUG"])
