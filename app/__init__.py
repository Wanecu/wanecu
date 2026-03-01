from flask import Flask, render_template
from config import Config
from .extensions import db, login_manager, migrate
from .auth import auth_bp
from .games import games_bp


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_message = "⚠️ Сначала войдите в аккаунт, чтобы получить доступ."
    login_manager.login_message_category = "warning"
    migrate.init_app(app, db)
    login_manager.login_view = "auth.login"

    app.register_blueprint(auth_bp)
    app.register_blueprint(games_bp)

    @app.route("/")
    def index():
        return render_template("index.html")

    return app


from app import models
