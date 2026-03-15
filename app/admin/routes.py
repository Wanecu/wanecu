from functools import wraps
from flask import render_template, redirect, url_for, flash, abort, request, session
from flask_login import logout_user, current_user
from . import admin_bp
from ..models import AdminAccount, Game, User
from ..extensions import db


# ======= КОНТЕКСТ — доступен во всех шаблонах =======

@admin_bp.app_context_processor
def inject_admin_session():
    return {
        "admin_logged_in": session.get("admin_logged_in", False),
        "admin_login_name": session.get("admin_login", "")
    }


# ======= ПРОВЕРКА СЕССИИ =======

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return redirect(url_for("admin.admin_login"))
        return f(*args, **kwargs)
    return decorated_function


# ======= ВХОД =======

@admin_bp.route("/login", methods=["GET", "POST"])
def admin_login():
    # Обычный пользователь — запрет
    if current_user.is_authenticated:
        abort(403)

    # Уже вошёл как админ — на дашборд
    if session.get("admin_logged_in"):
        return redirect(url_for("admin.dashboard"))

    error = None
    if request.method == "POST":
        login = request.form.get("login", "").strip()
        password = request.form.get("password", "")
        admin = AdminAccount.query.filter_by(login=login).first()
        if admin and admin.check_password(password):
            session.clear()
            session["admin_logged_in"] = True
            session["admin_login"] = admin.login
            session.permanent = False
            return redirect(url_for("admin.dashboard"))
        else:
            error = "⚠️ Неверный логин или пароль."

    return render_template("admin/login.html", error=error)


# ======= ВЫХОД =======

@admin_bp.route("/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("admin.admin_login"))


# ======= ДАШБОРД =======

@admin_bp.route("/dashboard")
@admin_required
def dashboard():
    users = User.query.order_by(User.created_at.desc()).all()
    games = Game.query.order_by(Game.created_at.desc()).all()
    total_views = sum(g.views for g in games)
    total_downloads = sum(g.downloads for g in games)
    return render_template("admin/dashboard.html",
                           users=users, games=games,
                           total_views=total_views,
                           total_downloads=total_downloads)


# ======= ПОЛЬЗОВАТЕЛИ =======

@admin_bp.route("/users")
@admin_required
def users():
    all_users = User.query.order_by(User.created_at.desc()).all()
    return render_template("admin/users.html", users=all_users)


@admin_bp.route("/users/<int:id>/delete", methods=["POST"])
@admin_required
def delete_user(id):
    user = User.query.get_or_404(id)
    db.session.delete(user)
    db.session.commit()
    flash(f"✅ Пользователь {user.username} удалён.", "success")
    return redirect(url_for("admin.users"))


@admin_bp.route("/users/<int:id>/ban", methods=["POST"])
@admin_required
def ban_user(id):
    user = User.query.get_or_404(id)
    user.is_banned = True
    db.session.commit()
    flash(f"🔨 {user.username} заблокирован.", "success")
    return redirect(url_for("admin.users"))


@admin_bp.route("/users/<int:id>/unban", methods=["POST"])
@admin_required
def unban_user(id):
    user = User.query.get_or_404(id)
    user.is_banned = False
    db.session.commit()
    flash(f"✅ {user.username} разблокирован.", "success")
    return redirect(url_for("admin.users"))


@admin_bp.route("/users/<int:id>/warn", methods=["POST"])
@admin_required
def warn_user(id):
    user = User.query.get_or_404(id)
    user.warnings = (user.warnings or 0) + 1
    db.session.commit()
    flash(f"⚠️ Предупреждение выдано {user.username} (всего: {user.warnings}).", "warning")
    return redirect(url_for("admin.users"))


@admin_bp.route("/users/<int:id>/unwarn", methods=["POST"])
@admin_required
def unwarn_user(id):
    user = User.query.get_or_404(id)
    if user.warnings and user.warnings > 0:
        user.warnings -= 1
    db.session.commit()
    flash(f"✅ Предупреждение снято с {user.username}.", "success")
    return redirect(url_for("admin.users"))


# ======= ИГРЫ =======

@admin_bp.route("/games")
@admin_required
def games():
    all_games = Game.query.order_by(Game.created_at.desc()).all()
    return render_template("admin/games.html", games=all_games)


@admin_bp.route("/games/<int:id>/delete", methods=["POST"])
@admin_required
def delete_game(id):
    game = Game.query.get_or_404(id)
    db.session.delete(game)
    db.session.commit()
    flash(f"✅ Игра «{game.title}» удалена.", "success")
    return redirect(url_for("admin.games"))