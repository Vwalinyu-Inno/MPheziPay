from flask import Flask
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

from app.config import Config
from app.models import db

# 1. Define the limiter here (BEFORE importing routes)
limiter = Limiter(key_func=get_remote_address, default_limits=[])


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)

    db.init_app(app)
    limiter.init_app(app)

    # 2. Import the blueprints INSIDE the function to avoid circular imports
    from app.routes.api import api_bp
    from app.routes.pages import pages_bp
    from app.routes.webhooks import webhooks_bp

    app.register_blueprint(pages_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(webhooks_bp)

    with app.app_context():
        db.create_all()

    return app