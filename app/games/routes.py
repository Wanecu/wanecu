from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from app.models import Game
from app.extensions import db
from sqlalchemy import or_
from werkzeug.utils import secure_filename
import os
from config import Config
from . import games_bp

@games_bp.route("/")
def index():
    query = request.args.get("q")
    games = Game.query

    if query:
        games = games.filter(
            or_(
                Game.title.ilike(f"%{query}%"),
                Game.description.ilike(f"%{query}%")
            )
        )

    games = games.order_by(Game.created_at.desc()).all()
    return render_template("index.html", games=games)

@games_bp.route("/download/<int:id>")
def download(id):
    game = Game.query.get_or_404(id)
    game.downloads += 1
    db.session.commit()

    return redirect(
        url_for('static', filename='uploads/files/' + game.file)
    )


@games_bp.route("/game/<int:id>")
def detail(id):
    game = Game.query.get_or_404(id)
    game.views += 1
    db.session.commit()
    return render_template("games/detail.html", game=game)


@games_bp.route("/create", methods=["GET", "POST"])
@login_required
def create():
    if request.method == "POST":
        image = request.files["image"]
        file = request.files["file"]

        image_name = secure_filename(image.filename)
        file_name = secure_filename(file.filename)

        image.save(os.path.join(Config.UPLOAD_FOLDER, "images", image_name))
        file.save(os.path.join(Config.UPLOAD_FOLDER, "files", file_name))

        game = Game(
            title=request.form["title"],
            description=request.form["description"],
            image=image_name,
            file=file_name,
            author=current_user
        )
        db.session.add(game)
        db.session.commit()
        flash("Игра успешно загружена!", "success")
        return redirect("/")

    return render_template("games/create.html")


@games_bp.route("/favorite/<int:id>")
@login_required
def favorite(id):
    game = Game.query.get_or_404(id)

    if game in current_user.favorites:
        current_user.favorites.remove(game)
    else:
        current_user.favorites.append(game)

    db.session.commit()
    return redirect(url_for("games.detail", id=id))