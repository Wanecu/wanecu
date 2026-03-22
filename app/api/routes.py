from flask import request, jsonify
from app.models import Game, Genre, User, Review, ReviewReport, Rating, GameVersion
from app.extensions import db
from sqlalchemy import or_
from functools import wraps
from werkzeug.utils import secure_filename
from config import Config
from . import api_bp
import jwt
import datetime
import os

SECRET_KEY = os.environ.get("SECRET_KEY", "api_secret_key_change_in_production")

ALLOWED_GAME_EXTENSIONS = {"zip", "rar", "7z"}
ALLOWED_IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "gif", "webp"}


def allowed_game_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_GAME_EXTENSIONS


def allowed_image_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_IMAGE_EXTENSIONS


# ======= JWT =======

def generate_token(user_id):
    payload = {
        "user_id": user_id,
        "exp": datetime.datetime.utcnow() + datetime.timedelta(days=7)
    }
    return jwt.encode(payload, SECRET_KEY, algorithm="HS256")


def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = None
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header.split(" ")[1]
        if not token:
            return jsonify({"error": "Токен не предоставлен"}), 401
        try:
            data = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
            user = User.query.get(data["user_id"])
            if not user:
                return jsonify({"error": "Пользователь не найден"}), 401
            if user.is_banned:
                return jsonify({"error": "Аккаунт заблокирован"}), 403
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "Токен истёк"}), 401
        except jwt.InvalidTokenError:
            return jsonify({"error": "Недействительный токен"}), 401
        return f(user, *args, **kwargs)
    return decorated


# ======= СЕРИАЛИЗАТОРЫ =======

def serialize_genre(g):
    return {"id": g.id, "name": g.name, "slug": g.slug}


def serialize_review(r):
    return {
        "id": r.id,
        "text": r.text,
        "created_at": r.created_at.strftime("%d.%m.%Y %H:%M"),
        "user": {"id": r.user_id, "username": r.user.username,
                 "avatar_url": f"/static/uploads/images/{r.user.avatar}"},
    }


def serialize_game(game, short=False):
    data = {
        "id": game.id,
        "title": game.title,
        "version": game.version or "1.0.0",
        "image_url": f"/static/uploads/images/{game.image}",
        "views": game.views,
        "downloads": game.downloads,
        "avg_rating": game.avg_rating(),
        "rating_count": game.rating_count(),
        "created_at": game.created_at.strftime("%d.%m.%Y"),
        "author": {"id": game.author_id, "username": game.author.username,
                   "avatar_url": f"/static/uploads/images/{game.author.avatar}"},
        "genres": [serialize_genre(g) for g in game.genres],
    }
    if not short:
        data["description"] = game.description
        data["file_url"] = f"/static/uploads/files/{game.file}"
        data["versions"] = [
            {"version": v.version, "changelog": v.changelog,
             "date": v.created_at.strftime("%d.%m.%Y")}
            for v in sorted(game.versions, key=lambda x: x.created_at, reverse=True)
        ]
        data["reviews"] = [serialize_review(r) for r in
                           sorted(game.reviews, key=lambda x: x.created_at, reverse=True)]
    return data


def serialize_user(user):
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "avatar_url": f"/static/uploads/images/{user.avatar}",
        "created_at": user.created_at.strftime("%d.%m.%Y"),
        "games_count": len(user.games),
        "is_banned": user.is_banned,
        "warnings": user.warnings or 0,
    }


# =============================================
# AUTH
# =============================================

@api_bp.route("/auth/login", methods=["POST"])
def api_login():
    """POST /api/auth/login  { email, password }"""
    data = request.get_json()
    if not data:
        return jsonify({"error": "Нет данных"}), 400
    user = User.query.filter_by(email=data.get("email", "").strip()).first()
    if not user or not user.check_password(data.get("password", "")):
        return jsonify({"error": "Неверный email или пароль"}), 401
    if user.is_banned:
        return jsonify({"error": "Аккаунт заблокирован"}), 403
    return jsonify({"token": generate_token(user.id), "user": serialize_user(user)}), 200


@api_bp.route("/auth/register", methods=["POST"])
def api_register():
    """POST /api/auth/register  { username, email, password }"""
    data = request.get_json()
    if not data:
        return jsonify({"error": "Нет данных"}), 400
    username = data.get("username", "").strip()
    email = data.get("email", "").strip()
    password = data.get("password", "")
    if not username or not email or not password:
        return jsonify({"error": "Заполните все поля"}), 400
    if len(password) < 6:
        return jsonify({"error": "Пароль минимум 6 символов"}), 400
    if User.query.filter_by(email=email).first():
        return jsonify({"error": "Email уже занят"}), 409
    if User.query.filter_by(username=username).first():
        return jsonify({"error": "Username уже занят"}), 409
    user = User(username=username, email=email, avatar="default.jpg")
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    return jsonify({"token": generate_token(user.id), "user": serialize_user(user)}), 201


@api_bp.route("/auth/me", methods=["GET"])
@token_required
def api_me(current_user):
    """GET /api/auth/me"""
    return jsonify({"user": serialize_user(current_user)}), 200


# =============================================
# GAMES
# =============================================

@api_bp.route("/games", methods=["GET"])
def api_games():
    """GET /api/games?q=&sort=newest|popular|downloads|rating&genre=slug&page=1&per_page=12"""
    query = request.args.get("q", "").strip()
    sort = request.args.get("sort", "newest")
    genre_slug = request.args.get("genre", "").strip()
    page = request.args.get("page", 1, type=int)
    per_page = min(request.args.get("per_page", 12, type=int), 50)

    games = Game.query
    if query:
        games = games.filter(
            or_(Game.title.ilike(f"%{query}%"), Game.description.ilike(f"%{query}%"))
        )
    if genre_slug:
        genre = Genre.query.filter_by(slug=genre_slug).first()
        if genre:
            games = games.filter(Game.genres.any(Genre.id == genre.id))

    if sort == "popular":
        games = games.order_by(Game.views.desc())
    elif sort == "downloads":
        games = games.order_by(Game.downloads.desc())
    else:
        games = games.order_by(Game.created_at.desc())

    paginated = games.paginate(page=page, per_page=per_page, error_out=False)
    items = paginated.items
    if sort == "rating":
        items = sorted(items, key=lambda g: g.avg_rating() or 0, reverse=True)

    return jsonify({
        "games": [serialize_game(g, short=True) for g in items],
        "total": paginated.total,
        "page": page,
        "per_page": per_page,
        "pages": paginated.pages,
    }), 200


@api_bp.route("/games/<int:id>", methods=["GET"])
def api_game_detail(id):
    """GET /api/games/<id>"""
    game = Game.query.get_or_404(id)
    return jsonify({"game": serialize_game(game)}), 200


# =============================================
# 📤 ЗАГРУЗКА ИГРЫ ЧЕРЕЗ API (НОВОЕ)
# =============================================

@api_bp.route("/games", methods=["POST"])
@token_required
def api_create_game(current_user):
    """
    POST /api/games
    Multipart form-data:
      - title      (str, обязательно)
      - description(str, обязательно)
      - version    (str, по умолчанию 1.0.0)
      - genres     (список id жанров, необязательно)
      - image      (файл: jpg/png/gif/webp, обязательно)
      - file       (файл: zip/rar/7z, обязательно)
    Header: Authorization: Bearer <token>
    """
    if current_user.is_banned:
        return jsonify({"error": "Аккаунт заблокирован"}), 403

    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    version = request.form.get("version", "1.0.0").strip()

    if not title or not description:
        return jsonify({"error": "Укажите название и описание"}), 400

    image = request.files.get("image")
    game_file = request.files.get("file")

    if not image or not image.filename:
        return jsonify({"error": "Загрузите обложку (image)"}), 400
    if not game_file or not game_file.filename:
        return jsonify({"error": "Загрузите файл игры (file)"}), 400

    if not allowed_image_file(image.filename):
        return jsonify({"error": "Обложка должна быть jpg, png, gif или webp"}), 400
    if not allowed_game_file(game_file.filename):
        return jsonify({"error": "Файл игры должен быть zip, rar или 7z"}), 400

    image_name = secure_filename(image.filename)
    file_name = secure_filename(game_file.filename)

    image.save(os.path.join(Config.UPLOAD_FOLDER, "images", image_name))
    game_file.save(os.path.join(Config.UPLOAD_FOLDER, "files", file_name))

    game = Game(
        title=title,
        description=description,
        image=image_name,
        file=file_name,
        version=version,
        author=current_user
    )

    genre_ids = request.form.getlist("genres")
    for gid in genre_ids:
        try:
            genre = Genre.query.get(int(gid))
            if genre:
                game.genres.append(genre)
        except (ValueError, TypeError):
            pass

    db.session.add(game)
    db.session.commit()

    return jsonify({"message": "Игра успешно загружена", "game": serialize_game(game)}), 201


# =============================================
# REVIEWS
# =============================================

@api_bp.route("/games/<int:id>/reviews", methods=["GET"])
def api_game_reviews(id):
    """GET /api/games/<id>/reviews"""
    Game.query.get_or_404(id)
    reviews = Review.query.filter_by(game_id=id).order_by(Review.created_at.desc()).all()
    return jsonify({"reviews": [serialize_review(r) for r in reviews]}), 200


@api_bp.route("/games/<int:id>/reviews", methods=["POST"])
@token_required
def api_add_review(current_user, id):
    """POST /api/games/<id>/reviews  { text }"""
    Game.query.get_or_404(id)
    data = request.get_json()
    if not data:
        return jsonify({"error": "Нет данных"}), 400
    text = data.get("text", "").strip()
    if not text:
        return jsonify({"error": "Текст отзыва не может быть пустым"}), 400
    if len(text) > 1000:
        return jsonify({"error": "Отзыв слишком длинный (макс. 1000 символов)"}), 400
    review = Review(game_id=id, user_id=current_user.id, text=text)
    db.session.add(review)
    db.session.commit()
    return jsonify({"review": serialize_review(review)}), 201


@api_bp.route("/reviews/<int:id>", methods=["DELETE"])
@token_required
def api_delete_review(current_user, id):
    """DELETE /api/reviews/<id>"""
    review = Review.query.get_or_404(id)
    if review.user_id != current_user.id:
        return jsonify({"error": "Нет доступа"}), 403
    ReviewReport.query.filter_by(review_id=id).delete()
    db.session.delete(review)
    db.session.commit()
    return jsonify({"message": "Отзыв удалён"}), 200


# =============================================
# RATING
# =============================================

@api_bp.route("/games/<int:id>/rate", methods=["POST"])
@token_required
def api_rate_game(current_user, id):
    """POST /api/games/<id>/rate  { value: 1-5 }"""
    game = Game.query.get_or_404(id)
    data = request.get_json()
    value = data.get("value") if data else None
    if not isinstance(value, int) or not (1 <= value <= 5):
        return jsonify({"error": "Значение должно быть от 1 до 5"}), 400
    existing = Rating.query.filter_by(game_id=id, user_id=current_user.id).first()
    if existing:
        existing.value = value
    else:
        db.session.add(Rating(game_id=id, user_id=current_user.id, value=value))
    db.session.commit()
    return jsonify({
        "avg_rating": game.avg_rating(),
        "rating_count": game.rating_count(),
        "user_rating": value,
    }), 200


# =============================================
# FAVORITES
# =============================================

@api_bp.route("/users/me/favorites", methods=["GET"])
@token_required
def api_favorites(current_user):
    """GET /api/users/me/favorites"""
    return jsonify({
        "favorites": [serialize_game(g, short=True) for g in current_user.favorites]
    }), 200


@api_bp.route("/users/me/favorites/<int:game_id>", methods=["POST"])
@token_required
def api_add_favorite(current_user, game_id):
    """POST /api/users/me/favorites/<game_id>"""
    game = Game.query.get_or_404(game_id)
    if game not in current_user.favorites:
        current_user.favorites.append(game)
        db.session.commit()
    return jsonify({"message": "Добавлено в избранное"}), 200


@api_bp.route("/users/me/favorites/<int:game_id>", methods=["DELETE"])
@token_required
def api_remove_favorite(current_user, game_id):
    """DELETE /api/users/me/favorites/<game_id>"""
    game = Game.query.get_or_404(game_id)
    if game in current_user.favorites:
        current_user.favorites.remove(game)
        db.session.commit()
    return jsonify({"message": "Убрано из избранного"}), 200


# =============================================
# USERS
# =============================================

@api_bp.route("/users/<int:id>", methods=["GET"])
def api_user(id):
    """GET /api/users/<id>"""
    user = User.query.get_or_404(id)
    data = serialize_user(user)
    data["games"] = [serialize_game(g, short=True) for g in user.games]
    return jsonify({"user": data}), 200


@api_bp.route("/users/by/<username>", methods=["GET"])
def api_user_by_username(username):
    """GET /api/users/by/<username>"""
    user = User.query.filter_by(username=username).first_or_404()
    data = serialize_user(user)
    data["games"] = [serialize_game(g, short=True) for g in user.games]
    return jsonify({"user": data}), 200


# =============================================
# 🔍 ПОИСК ПОЛЬЗОВАТЕЛЕЙ ПО НИКУ (НОВОЕ)
# =============================================

@api_bp.route("/users/search", methods=["GET"])
def api_search_users():
    """
    GET /api/users/search?q=ник&page=1&per_page=10
    Ищет пользователей по частичному совпадению username.
    """
    query = request.args.get("q", "").strip()
    page = request.args.get("page", 1, type=int)
    per_page = min(request.args.get("per_page", 10, type=int), 50)

    if not query:
        return jsonify({"error": "Укажите параметр q для поиска"}), 400

    users = User.query.filter(
        User.username.ilike(f"%{query}%")
    ).order_by(User.username).paginate(page=page, per_page=per_page, error_out=False)

    return jsonify({
        "users": [serialize_user(u) for u in users.items],
        "total": users.total,
        "page": page,
        "per_page": per_page,
        "pages": users.pages,
    }), 200


# =============================================
# 📊 СТАТИСТИКА КОНКРЕТНОГО ПОЛЬЗОВАТЕЛЯ (НОВОЕ)
# =============================================

@api_bp.route("/users/<int:id>/stats", methods=["GET"])
def api_user_stats(id):
    """
    GET /api/users/<id>/stats
    Подробная статистика пользователя:
    игры, просмотры, скачивания, отзывы, рейтинги, избранное.
    """
    user = User.query.get_or_404(id)
    games = user.games

    total_views = sum(g.views for g in games)
    total_downloads = sum(g.downloads for g in games)
    total_reviews = Review.query.filter_by(user_id=id).count()
    total_ratings = Rating.query.filter_by(user_id=id).count()
    total_favorites = len(user.favorites)

    # Топ игра по просмотрам
    top_game = max(games, key=lambda g: g.views) if games else None

    # Средний рейтинг игр пользователя
    ratings = [g.avg_rating() for g in games if g.avg_rating()]
    avg_rating = round(sum(ratings) / len(ratings), 2) if ratings else None

    return jsonify({
        "user": {
            "id": user.id,
            "username": user.username,
            "avatar_url": f"/static/uploads/images/{user.avatar}",
            "created_at": user.created_at.strftime("%d.%m.%Y"),
        },
        "stats": {
            "games_count": len(games),
            "total_views": total_views,
            "total_downloads": total_downloads,
            "total_reviews_written": total_reviews,
            "total_ratings_given": total_ratings,
            "total_favorites": total_favorites,
            "avg_games_rating": avg_rating,
            "top_game": {
                "id": top_game.id,
                "title": top_game.title,
                "views": top_game.views,
                "downloads": top_game.downloads,
            } if top_game else None,
        }
    }), 200


@api_bp.route("/users/by/<username>/stats", methods=["GET"])
def api_user_stats_by_username(username):
    """GET /api/users/by/<username>/stats  — статистика по нику"""
    user = User.query.filter_by(username=username).first_or_404()
    return api_user_stats(user.id)


# =============================================
# GENRES
# =============================================

@api_bp.route("/genres", methods=["GET"])
def api_genres():
    """GET /api/genres"""
    genres = Genre.query.order_by(Genre.name).all()
    return jsonify({"genres": [serialize_genre(g) for g in genres]}), 200


# =============================================
# STATS
# =============================================

@api_bp.route("/stats", methods=["GET"])
def api_stats():
    """GET /api/stats"""
    return jsonify({
        "total_games":     Game.query.count(),
        "total_users":     User.query.count(),
        "total_views":     db.session.query(db.func.sum(Game.views)).scalar() or 0,
        "total_downloads": db.session.query(db.func.sum(Game.downloads)).scalar() or 0,
        "total_genres":    Genre.query.count(),
        "total_reviews":   Review.query.count(),
    }), 200


# =============================================
# ОБРАБОТЧИКИ ОШИБОК
# =============================================

@api_bp.errorhandler(404)
def not_found(e):
    return jsonify({"error": "Не найдено"}), 404


@api_bp.errorhandler(405)
def method_not_allowed(e):
    return jsonify({"error": "Метод не разрешён"}), 405