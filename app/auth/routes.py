from flask import render_template, request, redirect, url_for, flash
from flask_login import login_user, logout_user, login_required, current_user
from flask import current_app
from app.models import User
from app.extensions import db
from werkzeug.utils import secure_filename
import os
from config import Config
from . import auth_bp


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        user = User(
            username=request.form["username"],
            email=request.form["email"],
            role="user",
            avatar="default.png"
        )
        user.set_password(request.form["password"])
        db.session.add(user)
        db.session.commit()
        return redirect(url_for("auth.login"))
    return render_template("auth/register.html")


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

        login_user(user)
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
    if request.method == "POST":
        current_user.username = request.form["username"]

        file = request.files.get("avatar")
        if file:
            filename = secure_filename(file.filename)
            path = os.path.join(Config.UPLOAD_FOLDER, "images", filename)
            file.save(path)
            current_user.avatar = filename

        db.session.commit()

    return render_template("profile.html")
