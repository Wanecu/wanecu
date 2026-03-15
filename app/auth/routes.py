from flask import render_template, request, redirect, url_for, flash
from flask_login import login_user, logout_user, login_required, current_user
from app.models import User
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
        existing_email = User.query.filter_by(email=form.email.data).first()
        if existing_email:
            flash("Аккаунт с этой почтой уже существует", "danger")
            return render_template("auth/register.html", form=form)

        existing_username = User.query.filter_by(username=form.username.data).first()
        if existing_username:
            flash("Этот username уже занят", "danger")
            return render_template("auth/register.html", form=form)

        user = User(
            username=form.username.data,
            email=form.email.data,
            role="user",
            avatar="default.png"
        )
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

        # Проверка бана
        if user.is_banned:
            flash("🔨 Ваш аккаунт заблокирован администратором. Доступ запрещён.", "danger")
            return redirect(url_for("auth.login"))

        login_user(user)

        # Показать предупреждения при входе
        if user.warnings and user.warnings > 0:
            flash(f"⚠️ У вас {user.warnings} предупреждение(й) от администратора. Пожалуйста, соблюдайте правила сайта.", "warning")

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
    # Заблокированный не может менять профиль
    if current_user.is_banned:
        flash("🔨 Ваш аккаунт заблокирован. Редактирование недоступно.", "danger")
        return redirect("/")

    if request.method == "POST":
        current_user.username = request.form["username"]

        file = request.files.get("avatar")
        if file and file.filename:
            filename = secure_filename(file.filename)
            path = os.path.join(Config.UPLOAD_FOLDER, "images", filename)
            file.save(path)
            current_user.avatar = filename

        db.session.commit()
        flash("✅ Профиль обновлён!", "success")

    return render_template("profile.html")