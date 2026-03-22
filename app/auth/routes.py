from flask import render_template, request, redirect, url_for, flash
from flask_login import login_user, logout_user, login_required, current_user
from app.models import User, DeveloperRequest, Review
from app.extensions import db
from app.auth.forms import RegisterForm
from werkzeug.utils import secure_filename
import os
from config import Config
from . import auth_bp


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    form = RegisterForm()
    if form.validate_on_submit():
        if User.query.filter_by(email=form.email.data).first():
            flash("Аккаунт с этой почтой уже существует", "danger")
            return render_template("auth/register.html", form=form)
        if User.query.filter_by(username=form.username.data).first():
            flash("Этот username уже занят", "danger")
            return render_template("auth/register.html", form=form)
        user = User(username=form.username.data, email=form.email.data, role="user", avatar="default.jpg")
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()
        flash("Регистрация успешна!", "success")
        return redirect(url_for("auth.login"))
    return render_template("auth/register.html", form=form)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email")
        password = request.form.get("password")
        user = User.query.filter_by(email=email).first()
        if not user:
            flash("⚠️ Аккаунт с таким email не найден!", "warning")
            return redirect(url_for("auth.login"))
        if not user.check_password(password):
            flash("⚠️ Неверный пароль!", "danger")
            return redirect(url_for("auth.login"))
        if user.is_banned:
            flash("🔨 Ваш аккаунт заблокирован администратором. Доступ запрещён.", "danger")
            return redirect(url_for("auth.login"))
        login_user(user)
        if user.warnings and user.warnings > 0:
            flash(f"⚠️ У вас {user.warnings} предупреждение(й) от администратора.", "warning")
        flash(f"✅ Добро пожаловать, {user.username}!", "success")
        return redirect("/")
    return render_template("auth/login.html")


@auth_bp.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect("/")


@auth_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if current_user.is_banned:
        flash("🔨 Ваш аккаунт заблокирован. Редактирование недоступно.", "danger")
        return redirect("/")

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        bio = request.form.get("bio", "").strip()

        if username:
            current_user.username = username

        # Обрезаем bio до 300 символов
        current_user.bio = bio[:150]

        file = request.files.get("avatar")
        if file and file.filename:
            filename = secure_filename(file.filename)
            path = os.path.join(Config.UPLOAD_FOLDER, "images", filename)
            file.save(path)
            current_user.avatar = filename

        db.session.commit()
        flash("✅ Профиль обновлён!", "success")
        return redirect(url_for("auth.profile"))

    return render_template("profile.html")


@auth_bp.route("/user/<username>")
def user_profile(username):
    user = User.query.filter_by(username=username).first_or_404()
    games = user.games
    total_views = sum(g.views for g in games)
    total_downloads = sum(g.downloads for g in games)

    # Лента активности
    activity = []
    activity.append({
        "type": "register",
        "icon": "🎉",
        "text": "Зарегистрировался на сайте",
        "date": user.created_at,
    })
    for game in games:
        activity.append({
            "type": "game_upload",
            "icon": "🎮",
            "text": f"Опубликовал игру «{game.title}»",
            "date": game.created_at,
            "link": f"/game/{game.id}",
            "link_text": game.title,
        })
        for version in game.versions:
            activity.append({
                "type": "game_update",
                "icon": "📦",
                "text": f"Обновил «{game.title}» до версии v{version.version}",
                "date": version.created_at,
                "link": f"/game/{game.id}",
                "link_text": game.title,
                "extra": version.changelog if version.changelog else None,
            })
    reviews = Review.query.filter_by(user_id=user.id).all()
    for review in reviews:
        activity.append({
            "type": "review",
            "icon": "💬",
            "text": f"Оставил отзыв на игру «{review.game.title}»",
            "date": review.created_at,
            "link": f"/game/{review.game_id}",
            "link_text": review.game.title,
            "extra": review.text[:80] + ("..." if len(review.text) > 80 else ""),
        })
    activity.sort(key=lambda x: x["date"], reverse=True)

    return render_template(
        "auth/user_profile.html",
        profile_user=user,
        games=games,
        total_views=total_views,
        total_downloads=total_downloads,
        activity=activity,
    )


@auth_bp.route("/request-developer", methods=["POST"])
@login_required
def request_developer():
    if current_user.is_banned:
        flash("🔨 Ваш аккаунт заблокирован.", "danger")
        return redirect("/")
    if current_user.is_developer():
        flash("✅ У вас уже есть роль разработчика.", "info")
        return redirect("/")
    existing = DeveloperRequest.query.filter_by(user_id=current_user.id, status="pending").first()
    if existing:
        flash("⏳ Ваша заявка уже отправлена.", "warning")
        return redirect(url_for("games.create"))
    reason = request.form.get("reason", "").strip()
    if not reason or len(reason) < 20:
        flash("❌ Напишите причину подробнее (минимум 20 символов).", "danger")
        return redirect(url_for("games.create"))
    if len(reason) > 1000:
        flash("❌ Слишком длинное сообщение (максимум 1000 символов).", "danger")
        return redirect(url_for("games.create"))
    db.session.add(DeveloperRequest(user_id=current_user.id, reason=reason))
    db.session.commit()
    flash("✅ Заявка отправлена!", "success")
    return redirect(url_for("games.create"))