from flask import Flask
from config import Config
from .extensions import db, login_manager, migrate
from .auth import auth_bp
from .games import games_bp
from .admin import admin_bp
from .api import api_bp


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
    app.register_blueprint(admin_bp)
    app.register_blueprint(api_bp)

    from flask import render_template

    @app.route("/")
    def landing():
        return render_template("landing.html")

    return app


from app import models