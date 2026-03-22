from flask import render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.models import Game, GameVersion, Genre, Review, ReviewReport, Rating
from app.extensions import db
from sqlalchemy import or_
from werkzeug.utils import secure_filename
from datetime import datetime, timedelta
import os
from config import Config
from . import games_bp

ALLOWED_GAME_EXTENSIONS = {"zip", "rar", "7z"}
ALLOWED_IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "gif", "webp"}


def allowed_game_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_GAME_EXTENSIONS


def allowed_image_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_IMAGE_EXTENSIONS


@games_bp.route("/games")
def index():
    query = request.args.get("q", "").strip()
    sort = request.args.get("sort", "newest")
    genre_slug = request.args.get("genre", "").strip()

    games = Game.query

    if query:
        games = games.filter(
            or_(Game.title.ilike(f"%{query}%"), Game.description.ilike(f"%{query}%"))
        )

    current_genre = None
    if genre_slug:
        current_genre = Genre.query.filter_by(slug=genre_slug).first()
        if current_genre:
            games = games.filter(Game.genres.any(Genre.id == current_genre.id))

    if sort == "popular":
        games = games.order_by(Game.views.desc())
    elif sort == "downloads":
        games = games.order_by(Game.downloads.desc())
    else:
        games = games.order_by(Game.created_at.desc())

    games = games.all()

    # Сортировка по рейтингу — после выборки (avg_rating — метод Python)
    if sort == "rating":
        games = sorted(games, key=lambda g: g.avg_rating() or 0, reverse=True)

    all_genres = Genre.query.order_by(Genre.name).all()

    top_ids = []
    for g in Game.query.order_by(Game.views.desc()).limit(3).all():
        if g.views > 0:
            top_ids.append(g.id)

    week_ago = datetime.utcnow() - timedelta(days=7)
    new_ids = [g.id for g in Game.query.filter(Game.created_at >= week_ago).all()]

    favorite_ids = []
    if current_user.is_authenticated:
        favorite_ids = [g.id for g in current_user.favorites]

    return render_template(
        "index.html",
        games=games, query=query, sort=sort,
        genre_slug=genre_slug, current_genre=current_genre,
        all_genres=all_genres, favorite_ids=favorite_ids,
        top_ids=top_ids, new_ids=new_ids
    )


@games_bp.route("/download/<int:id>")
def download(id):
    game = Game.query.get_or_404(id)
    game.downloads += 1
    db.session.commit()
    return redirect(url_for('static', filename='uploads/files/' + game.file))


@games_bp.route("/game/<int:id>")
def detail(id):
    game = Game.query.get_or_404(id)
    game.views += 1
    db.session.commit()

    is_favorite = False
    user_rating = None
    if current_user.is_authenticated:
        is_favorite = game in current_user.favorites
        existing = Rating.query.filter_by(game_id=id, user_id=current_user.id).first()
        if existing:
            user_rating = existing.value

    reviews = Review.query.filter_by(game_id=id).order_by(Review.created_at.desc()).all()

    reported_ids = set()
    if current_user.is_authenticated:
        reported_ids = {
            r.review_id for r in ReviewReport.query.filter_by(reporter_id=current_user.id).all()
        }

    chart_labels = []
    for i in range(6, -1, -1):
        day = datetime.utcnow() - timedelta(days=i)
        chart_labels.append(day.strftime("%d.%m"))

    if game.views > 0:
        weights = [1, 1, 2, 2, 3, 4, 5]
        total = game.views
        s = sum(weights)
        chart_views = [round(total * w / s) for w in weights]
    else:
        chart_views = [0] * 7

    return render_template(
        "games/detail.html",
        game=game,
        is_favorite=is_favorite,
        user_rating=user_rating,
        reviews=reviews,
        reported_ids=reported_ids,
        chart_labels=chart_labels,
        chart_views=chart_views
    )


@games_bp.route("/game/<int:id>/rate", methods=["POST"])
@login_required
def rate_game(id):
    if current_user.is_banned:
        return jsonify({"error": "banned"}), 403

    value = request.json.get("value")
    if not value or not isinstance(value, int) or value < 1 or value > 5:
        return jsonify({"error": "Неверное значение"}), 400

    existing = Rating.query.filter_by(game_id=id, user_id=current_user.id).first()
    if existing:
        existing.value = value
    else:
        db.session.add(Rating(game_id=id, user_id=current_user.id, value=value))

    db.session.commit()
    game = Game.query.get(id)
    return jsonify({"avg": game.avg_rating(), "count": game.rating_count(), "user_rating": value})


@games_bp.route("/game/<int:id>/review", methods=["POST"])
@login_required
def add_review(id):
    if current_user.is_banned:
        flash("🔨 Ваш аккаунт заблокирован.", "danger")
        return redirect(url_for("games.detail", id=id))

    text = request.form.get("text", "").strip()
    if not text:
        flash("❌ Отзыв не может быть пустым.", "danger")
        return redirect(url_for("games.detail", id=id))

    if len(text) > 1000:
        flash("❌ Отзыв слишком длинный (максимум 1000 символов).", "danger")
        return redirect(url_for("games.detail", id=id))

    review = Review(game_id=id, user_id=current_user.id, text=text)
    db.session.add(review)
    db.session.commit()
    flash("✅ Отзыв добавлен!", "success")
    return redirect(url_for("games.detail", id=id))


@games_bp.route("/review/<int:id>/report", methods=["POST"])
@login_required
def report_review(id):
    review = Review.query.get_or_404(id)
    if review.user_id == current_user.id:
        flash("❌ Нельзя пожаловаться на свой отзыв.", "danger")
        return redirect(url_for("games.detail", id=review.game_id))

    existing = ReviewReport.query.filter_by(review_id=id, reporter_id=current_user.id).first()
    if existing:
        flash("⚠️ Вы уже пожаловались на этот отзыв.", "warning")
        return redirect(url_for("games.detail", id=review.game_id))

    reason = request.form.get("reason", "").strip()
    db.session.add(ReviewReport(review_id=id, reporter_id=current_user.id, reason=reason or "Без причины"))
    db.session.commit()
    flash("✅ Жалоба отправлена администратору.", "success")
    return redirect(url_for("games.detail", id=review.game_id))


@games_bp.route("/create", methods=["GET", "POST"])
@login_required
def create():
    if current_user.is_banned:
        flash("🔨 Ваш аккаунт заблокирован.", "danger")
        return redirect("/")

    all_genres = Genre.query.order_by(Genre.name).all()

    if request.method == "POST":
        image = request.files["image"]
        file = request.files["file"]

        if not allowed_image_file(image.filename):
            flash("❌ Обложка должна быть изображением.", "danger")
            return render_template("games/create.html", all_genres=all_genres)

        if not allowed_game_file(file.filename):
            flash("❌ Файл игры должен быть архивом: ZIP, RAR или 7z.", "danger")
            return render_template("games/create.html", all_genres=all_genres)

        image_name = secure_filename(image.filename)
        file_name = secure_filename(file.filename)
        image.save(os.path.join(Config.UPLOAD_FOLDER, "images", image_name))
        file.save(os.path.join(Config.UPLOAD_FOLDER, "files", file_name))

        game = Game(
            title=request.form["title"],
            description=request.form["description"],
            image=image_name, file=file_name,
            version=request.form.get("version", "1.0.0"),
            author=current_user
        )
        for gid in request.form.getlist("genres"):
            genre = Genre.query.get(int(gid))
            if genre:
                game.genres.append(genre)

        db.session.add(game)
        db.session.commit()
        flash("✅ Игра успешно загружена!", "success")
        return redirect("/games")

    return render_template("games/create.html", all_genres=all_genres)


@games_bp.route("/favorite/<int:id>", methods=["POST"])
@login_required
def favorite(id):
    if current_user.is_banned:
        flash("🔨 Ваш аккаунт заблокирован.", "danger")
        return redirect(url_for("games.detail", id=id))

    game = Game.query.get_or_404(id)
    if game in current_user.favorites:
        current_user.favorites.remove(game)
    else:
        current_user.favorites.append(game)

    db.session.commit()

    # Возврат на страницу откуда пришли
    next_url = request.referrer or "/games"
    return redirect(next_url)


@games_bp.route("/favorites")
@login_required
def favorites():
    games = current_user.favorites
    favorite_ids = [g.id for g in games]
    return render_template("games/favorites.html", games=games, favorite_ids=favorite_ids)


@games_bp.route("/game/<int:id>/edit", methods=["GET", "POST"])
@login_required
def edit(id):
    if current_user.is_banned:
        flash("🔨 Ваш аккаунт заблокирован.", "danger")
        return redirect(url_for("games.detail", id=id))

    game = Game.query.get_or_404(id)
    if game.author_id != current_user.id:
        flash("У вас нет прав редактировать эту игру.", "danger")
        return redirect(url_for("games.detail", id=id))

    all_genres = Genre.query.order_by(Genre.name).all()

    if request.method == "POST":
        game.title = request.form["title"]
        game.description = request.form["description"]
        new_version = request.form.get("version", "").strip()
        changelog = request.form.get("changelog", "").strip()

        game.genres = []
        for gid in request.form.getlist("genres"):
            genre = Genre.query.get(int(gid))
            if genre:
                game.genres.append(genre)

        image = request.files.get("image")
        if image and image.filename:
            if not allowed_image_file(image.filename):
                flash("❌ Обложка должна быть изображением.", "danger")
                return render_template("games/edit.html", game=game, all_genres=all_genres)
            image_name = secure_filename(image.filename)
            image.save(os.path.join(Config.UPLOAD_FOLDER, "images", image_name))
            game.image = image_name

        file = request.files.get("file")
        if file and file.filename:
            if not allowed_game_file(file.filename):
                flash("❌ Файл игры должен быть архивом.", "danger")
                return render_template("games/edit.html", game=game, all_genres=all_genres)
            new_file_name = secure_filename(file.filename)
            file.save(os.path.join(Config.UPLOAD_FOLDER, "files", new_file_name))
            if new_version and new_version != game.version:
                db.session.add(GameVersion(
                    game_id=game.id, version=game.version,
                    changelog=changelog, file=game.file
                ))
            game.file = new_file_name

        if new_version and new_version != game.version:
            game.version = new_version

        db.session.commit()
        flash("✅ Игра успешно обновлена!", "success")
        return redirect(url_for("games.detail", id=id))

    return render_template("games/edit.html", game=game, all_genres=all_genres)