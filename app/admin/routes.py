from functools import wraps
from flask import render_template, redirect, url_for, flash, abort, request, session
from flask_login import logout_user, current_user
from datetime import datetime
from . import admin_bp
from ..models import AdminAccount, Game, User, Review, ReviewReport, DeveloperRequest
from ..extensions import db


@admin_bp.app_context_processor
def inject_admin_session():
    return {
        "admin_logged_in": session.get("admin_logged_in", False),
        "admin_login_name": session.get("admin_login", "")
    }


def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return redirect(url_for("admin.admin_login"))
        return f(*args, **kwargs)
    return decorated_function


@admin_bp.route("/login", methods=["GET", "POST"])
def admin_login():
    if current_user.is_authenticated:
        abort(403)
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


@admin_bp.route("/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("admin.admin_login"))


@admin_bp.route("/dashboard")
@admin_required
def dashboard():
    users = User.query.order_by(User.created_at.desc()).all()
    games = Game.query.order_by(Game.created_at.desc()).all()
    total_views = sum(g.views for g in games)
    total_downloads = sum(g.downloads for g in games)

    pending_reports = ReviewReport.query.filter_by(resolved=False)\
        .order_by(ReviewReport.created_at.desc()).all()

    pending_dev_requests = DeveloperRequest.query.filter_by(status="pending")\
        .order_by(DeveloperRequest.created_at.desc()).all()

    return render_template("admin/dashboard.html",
                           users=users, games=games,
                           total_views=total_views,
                           total_downloads=total_downloads,
                           pending_reports=pending_reports,
                           pending_dev_requests=pending_dev_requests)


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


# ======= ОТЗЫВЫ =======

@admin_bp.route("/reviews/<int:id>/delete", methods=["POST"])
@admin_required
def delete_review(id):
    review = Review.query.get_or_404(id)
    game_id = review.game_id
    ReviewReport.query.filter_by(review_id=id).delete()
    db.session.delete(review)
    db.session.commit()
    flash("✅ Отзыв удалён.", "success")
    next_url = request.form.get("next", url_for("games.detail", id=game_id))
    return redirect(next_url)


# ======= ЖАЛОБЫ =======

@admin_bp.route("/reports")
@admin_required
def reports():
    pending = ReviewReport.query.filter_by(resolved=False)\
        .order_by(ReviewReport.created_at.desc()).all()
    resolved = ReviewReport.query.filter_by(resolved=True)\
        .order_by(ReviewReport.created_at.desc()).limit(20).all()
    return render_template("admin/reports.html", pending=pending, resolved=resolved)


@admin_bp.route("/reports/<int:id>/resolve", methods=["POST"])
@admin_required
def resolve_report(id):
    report = ReviewReport.query.get_or_404(id)
    report.resolved = True
    db.session.commit()
    flash("✅ Жалоба отмечена как рассмотренная.", "success")
    return redirect(url_for("admin.reports"))


@admin_bp.route("/reports/<int:id>/delete_review", methods=["POST"])
@admin_required
def report_delete_review(id):
    report = ReviewReport.query.get_or_404(id)
    review = report.review
    game_id = review.game_id
    ReviewReport.query.filter_by(review_id=review.id).update({"resolved": True})
    db.session.delete(review)
    db.session.commit()
    flash("✅ Отзыв удалён, все жалобы закрыты.", "success")
    return redirect(url_for("admin.reports"))


# ======= ЗАЯВКИ НА РОЛЬ РАЗРАБОТЧИКА =======

@admin_bp.route("/dev-requests")
@admin_required
def dev_requests():
    pending = DeveloperRequest.query.filter_by(status="pending")\
        .order_by(DeveloperRequest.created_at.desc()).all()
    reviewed = DeveloperRequest.query.filter(DeveloperRequest.status != "pending")\
        .order_by(DeveloperRequest.reviewed_at.desc()).limit(20).all()
    return render_template("admin/dev_requests.html", pending=pending, reviewed=reviewed)


@admin_bp.route("/dev-requests/<int:id>/approve", methods=["POST"])
@admin_required
def approve_dev_request(id):
    dev_req = DeveloperRequest.query.get_or_404(id)
    dev_req.status = "approved"
    dev_req.admin_comment = request.form.get("comment", "").strip()
    dev_req.reviewed_at = datetime.utcnow()
    dev_req.user.role = "developer"
    db.session.commit()
    flash(f"✅ Заявка одобрена. {dev_req.user.username} теперь разработчик.", "success")
    return redirect(url_for("admin.dev_requests"))


@admin_bp.route("/dev-requests/<int:id>/reject", methods=["POST"])
@admin_required
def reject_dev_request(id):
    dev_req = DeveloperRequest.query.get_or_404(id)
    dev_req.status = "rejected"
    dev_req.admin_comment = request.form.get("comment", "").strip()
    dev_req.reviewed_at = datetime.utcnow()
    db.session.commit()
    flash(f"❌ Заявка от {dev_req.user.username} отклонена.", "success")
    return redirect(url_for("admin.dev_requests"))