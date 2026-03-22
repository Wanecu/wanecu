from .extensions import db, login_manager
from flask_login import UserMixin
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

favorites = db.Table(
    "favorites",
    db.Column("user_id", db.Integer, db.ForeignKey("user.id")),
    db.Column("game_id", db.Integer, db.ForeignKey("game.id"))
)

game_genres = db.Table(
    "game_genres",
    db.Column("game_id", db.Integer, db.ForeignKey("game.id")),
    db.Column("genre_id", db.Integer, db.ForeignKey("genre.id"))
)


class AdminAccount(db.Model):
    __tablename__ = "admin_accounts"
    id = db.Column(db.Integer, primary_key=True)
    login = db.Column(db.String(64), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    avatar = db.Column(db.String(128), nullable=False, default="default.jpg")
    role = db.Column(db.String(20), default="user")
    bio = db.Column(db.String(150), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    downloads = db.Column(db.Integer, default=0)
    is_banned = db.Column(db.Boolean, default=False)
    warnings = db.Column(db.Integer, default=0)

    favorites = db.relationship("Game", secondary=favorites, backref="liked_by")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def get_id(self):
        return str(self.id)

    def is_developer(self):
        return self.role in ("developer", "admin")


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


class Genre(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), unique=True, nullable=False)
    slug = db.Column(db.String(64), unique=True, nullable=False)

    def __repr__(self):
        return f"<Genre {self.name}>"


class Game(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), index=True)
    description = db.Column(db.Text)
    image = db.Column(db.String(200))
    file = db.Column(db.String(200))
    version = db.Column(db.String(50), default="1.0.0")
    views = db.Column(db.Integer, default=0, index=True)
    downloads = db.Column(db.Integer, default=0, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    author_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    author = db.relationship("User", backref="games")
    genres = db.relationship("Genre", secondary=game_genres, backref="games")

    def avg_rating(self):
        if not self.ratings:
            return None
        return round(sum(r.value for r in self.ratings) / len(self.ratings), 1)

    def rating_count(self):
        return len(self.ratings)


class Rating(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    game_id = db.Column(db.Integer, db.ForeignKey("game.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    value = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    game = db.relationship("Game", backref="ratings")
    user = db.relationship("User", backref="ratings")


class GameVersion(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    game_id = db.Column(db.Integer, db.ForeignKey("game.id"), nullable=False)
    version = db.Column(db.String(50), nullable=False)
    changelog = db.Column(db.Text)
    file = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    game = db.relationship("Game", backref="versions")


class Review(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    game_id = db.Column(db.Integer, db.ForeignKey("game.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    text = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    game = db.relationship("Game", backref="reviews")
    user = db.relationship("User", backref="reviews")


class ReviewReport(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    review_id = db.Column(db.Integer, db.ForeignKey("review.id"), nullable=False)
    reporter_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    reason = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    resolved = db.Column(db.Boolean, default=False)

    review = db.relationship("Review", backref="reports")
    reporter = db.relationship("User", backref="reports")


class DeveloperRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    reason = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), default="pending")
    admin_comment = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    reviewed_at = db.Column(db.DateTime)

    user = db.relationship("User", backref="dev_requests")