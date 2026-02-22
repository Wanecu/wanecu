from functools import wraps
from flask import render_template, redirect, url_for, flash, abort
from flask_login import login_user, current_user
from . import admin_bp
from ..models import User
from ..auth.forms import LoginForm


def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for("auth.login"))

        if current_user.role != "admin":
            abort(403)

        return f(*args, **kwargs)

    return decorated_function


@admin_bp.route("/login", methods=["GET", "POST"])
def admin_login():
    if current_user.is_authenticated and current_user.role != "admin":
        abort(403)

    if current_user.is_authenticated and current_user.role == "admin":
        return redirect(url_for("admin.dashboard"))

    form = LoginForm()

    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()

        if user and user.check_password(form.password.data):
            if user.role == "admin":
                login_user(user)
                return redirect(url_for("admin.dashboard"))
            else:
                abort(403)
        else:
            flash("Invalid credentials.")

    return render_template("admin/login.html", form=form)


@admin_bp.route("/dashboard")
@admin_required
def dashboard():
    return render_template("admin/dashboard.html")
