from flask import render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.models import Game, GameVersion, Genre
from app.extensions import db
from sqlalchemy import or_
from werkzeug.utils import secure_filename
import os
from config import Config
from . import games_bp

ALLOWED_GAME_EXTENSIONS = {"zip", "rar", "7z"}
ALLOWED_IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "gif", "webp"}


def allowed_game_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_GAME_EXTENSIONS


def allowed_image_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_IMAGE_EXTENSIONS


@games_bp.route("/")
def index():
    query = request.args.get("q", "").strip()
    sort = request.args.get("sort", "newest")
    genre_slug = request.args.get("genre", "").strip()

    games = Game.query

    if query:
        games = games.filter(
            or_(
                Game.title.ilike(f"%{query}%"),
                Game.description.ilike(f"%{query}%")
            )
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
    all_genres = Genre.query.order_by(Genre.name).all()

    favorite_ids = []
    if current_user.is_authenticated:
        favorite_ids = [g.id for g in current_user.favorites]

    return render_template(
        "index.html",
        games=games,
        query=query,
        sort=sort,
        genre_slug=genre_slug,
        current_genre=current_genre,
        all_genres=all_genres,
        favorite_ids=favorite_ids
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
    if current_user.is_authenticated:
        is_favorite = game in current_user.favorites

    return render_template("games/detail.html", game=game, is_favorite=is_favorite)


@games_bp.route("/create", methods=["GET", "POST"])
@login_required
def create():
    if current_user.is_banned:
        flash("🔨 Ваш аккаунт заблокирован. Выкладывание игр недоступно.", "danger")
        return redirect("/")

    all_genres = Genre.query.order_by(Genre.name).all()

    if request.method == "POST":
        image = request.files["image"]
        file = request.files["file"]

        if not allowed_image_file(image.filename):
            flash("❌ Обложка должна быть изображением (jpg, jpeg, png, gif, webp).", "danger")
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
            image=image_name,
            file=file_name,
            version=request.form.get("version", "1.0.0"),
            author=current_user
        )

        selected_genre_ids = request.form.getlist("genres")
        for gid in selected_genre_ids:
            genre = Genre.query.get(int(gid))
            if genre:
                game.genres.append(genre)

        db.session.add(game)
        db.session.commit()
        flash("✅ Игра успешно загружена!", "success")
        return redirect("/")

    return render_template("games/create.html", all_genres=all_genres)


@games_bp.route("/favorite/<int:id>", methods=["POST"])
@login_required
def favorite(id):
    if current_user.is_banned:
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"error": "banned"}), 403
        flash("🔨 Ваш аккаунт заблокирован.", "danger")
        return redirect(url_for("games.detail", id=id))

    game = Game.query.get_or_404(id)

    if game in current_user.favorites:
        current_user.favorites.remove(game)
        is_favorite = False
    else:
        current_user.favorites.append(game)
        is_favorite = True

    db.session.commit()

    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return jsonify({"is_favorite": is_favorite})

    return redirect(url_for("games.detail", id=id))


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
        flash("🔨 Ваш аккаунт заблокирован. Редактирование недоступно.", "danger")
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

        selected_genre_ids = request.form.getlist("genres")
        game.genres = []
        for gid in selected_genre_ids:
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
                flash("❌ Файл игры должен быть архивом: ZIP, RAR или 7z.", "danger")
                return render_template("games/edit.html", game=game, all_genres=all_genres)
            new_file_name = secure_filename(file.filename)
            file.save(os.path.join(Config.UPLOAD_FOLDER, "files", new_file_name))

            if new_version and new_version != game.version:
                version_record = GameVersion(
                    game_id=game.id,
                    version=game.version,
                    changelog=changelog,
                    file=game.file
                )
                db.session.add(version_record)

            game.file = new_file_name

        if new_version and new_version != game.version:
            game.version = new_version

        db.session.commit()
        flash("✅ Игра успешно обновлена!", "success")
        return redirect(url_for("games.detail", id=id))

    return render_template("games/edit.html", game=game, all_genres=all_genres)