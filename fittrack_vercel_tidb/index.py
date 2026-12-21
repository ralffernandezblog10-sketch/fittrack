
import os
import logging
import math
from datetime import datetime, timedelta, timezone
from functools import wraps

import jwt
from dotenv import load_dotenv

from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy

from sqlalchemy import URL, text
from sqlalchemy.exc import SQLAlchemyError, IntegrityError

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)


# ==================================================
# ENVIRONMENT CONFIGURATION
# ==================================================

load_dotenv()

logging.basicConfig(level=logging.INFO)

app = Flask(__name__)

SECRET_KEY = os.getenv("SECRET_KEY")

if not SECRET_KEY:
    raise RuntimeError("SECRET_KEY environment variable is missing.")

DB_HOST = os.getenv("DB_HOST")
DB_PORT = int(os.getenv("DB_PORT", "4000"))
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_NAME = os.getenv("DB_NAME", "fitness_tracker")

if not all([DB_HOST, DB_USER, DB_PASSWORD, DB_NAME]):
    raise RuntimeError(
        "Database environment variables are missing. "
        "Check DB_HOST, DB_USER, DB_PASSWORD and DB_NAME."
    )

app.config["SECRET_KEY"] = SECRET_KEY
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False


# ==================================================
# TIDB CLOUD CONNECTION
# ==================================================

database_url = URL.create(
    drivername="mysql+pymysql",
    username=DB_USER,
    password=DB_PASSWORD,
    host=DB_HOST,
    port=DB_PORT,
    database=DB_NAME,
    query={
        "ssl_verify_cert": "true"
    }
)

app.config["SQLALCHEMY_DATABASE_URI"] = database_url

app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
    "pool_pre_ping": True,
    "pool_recycle": 280,
    "pool_size": 1,
    "max_overflow": 0,
    "connect_args": {
        "connect_timeout": 15
    }
}

db = SQLAlchemy(app)


# ==================================================
# DATABASE MODELS
# ==================================================

class User(db.Model):

    __tablename__ = "users"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    username = db.Column(
        db.String(100),
        unique=True,
        nullable=False
    )

    email = db.Column(
        db.String(150),
        unique=True,
        nullable=False
    )

    password = db.Column(
        db.String(255),
        nullable=False
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )

    workouts = db.relationship(
        "Workout",
        backref="user",
        lazy=True,
        cascade="all, delete-orphan"
    )


class Workout(db.Model):

    __tablename__ = "workouts"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    exercise = db.Column(
        db.String(150),
        nullable=False
    )

    duration = db.Column(
        db.Integer,
        nullable=False
    )

    calories = db.Column(
        db.Integer,
        default=0,
        nullable=False
    )

    date = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )


# ==================================================
# RESPONSE HELPERS
# ==================================================

def error_response(message, status=400):

    return jsonify({
        "success": False,
        "message": message
    }), status


def get_json_data():

    return request.get_json(silent=True) or {}


def valid_number(value):

    return (
        isinstance(value, (int, float))
        and math.isfinite(value)
    )


# ==================================================
# JWT AUTHENTICATION
# ==================================================

def token_required(function):

    @wraps(function)
    def decorated(*args, **kwargs):

        authorization = request.headers.get(
            "Authorization", ""
        )

        parts = authorization.split()

        if len(parts) != 2 or parts[0].lower() != "bearer":

            return error_response(
                "Authorization token required",
                401
            )

        try:

            decoded = jwt.decode(
                parts[1],
                app.config["SECRET_KEY"],
                algorithms=["HS256"]
            )

            request.user_id = int(decoded["user_id"])

        except jwt.ExpiredSignatureError:

            return error_response(
                "Token expired",
                401
            )

        except (
            jwt.InvalidTokenError,
            ValueError,
            KeyError,
            TypeError
        ):

            return error_response(
                "Invalid token",
                401
            )

        return function(*args, **kwargs)

    return decorated


# ==================================================
# HOME
# ==================================================

@app.route("/", methods=["GET"])
def home():

    return jsonify({
        "success": True,
        "message": "FitTrack API is running",
        "status": "online",
        "version": "1.0"
    })


# ==================================================
# HEALTH CHECK
# ==================================================

@app.route("/health", methods=["GET"])
def health():

    try:

        with db.engine.connect() as connection:

            connection.execute(text("SELECT 1"))

        return jsonify({
            "success": True,
            "application": "FitTrack",
            "database": "Connected to TiDB Cloud",
            "status": "healthy"
        })

    except SQLAlchemyError:

        app.logger.exception(
            "Database health check failed"
        )

        return error_response(
            "Unable to connect to TiDB Cloud",
            503
        )


# ==================================================
# REGISTER
# ==================================================

@app.route("/register", methods=["POST"])
def register():

    data = get_json_data()

    username = str(
        data.get("username", "")
    ).strip()

    email = str(
        data.get("email", "")
    ).strip().lower()

    password = data.get("password", "")

    if not username or not email or not password:

        return error_response(
            "All fields are required"
        )

    if not isinstance(password, str):

        return error_response(
            "Invalid password"
        )

    if len(password) < 8:

        return error_response(
            "Password must be at least 8 characters"
        )

    if len(username) > 100 or len(email) > 150:

        return error_response(
            "Input is too long"
        )

    if "@" not in email:

        return error_response(
            "Invalid email address"
        )

    try:

        existing_user = User.query.filter(
            (User.username == username) |
            (User.email == email)
        ).first()

        if existing_user:

            return error_response(
                "Username or email already exists",
                409
            )

        user = User(
            username=username,
            email=email,
            password=generate_password_hash(password)
        )

        db.session.add(user)
        db.session.commit()

        return jsonify({
            "success": True,
            "message": "Registration successful",
            "user": {
                "id": user.id,
                "username": user.username,
                "email": user.email
            }
        }), 201

    except IntegrityError:

        db.session.rollback()

        return error_response(
            "Username or email already exists",
            409
        )

    except SQLAlchemyError:

        db.session.rollback()

        app.logger.exception(
            "Registration failed"
        )

        return error_response(
            "Database registration error",
            500
        )


# ==================================================
# LOGIN
# ==================================================

@app.route("/login", methods=["POST"])
def login():

    data = get_json_data()

    username = str(
        data.get("username", "")
    ).strip()

    password = data.get("password", "")

    if not username or not password:

        return error_response(
            "Username and password required"
        )

    if not isinstance(password, str):

        return error_response(
            "Invalid password"
        )

    try:

        user = User.query.filter_by(
            username=username
        ).first()

        if not user or not check_password_hash(
            user.password,
            password
        ):

            return error_response(
                "Invalid username or password",
                401
            )

        token = jwt.encode(
            {
                "user_id": user.id,
                "exp": datetime.now(timezone.utc)
                + timedelta(days=7)
            },
            app.config["SECRET_KEY"],
            algorithm="HS256"
        )

        return jsonify({
            "success": True,
            "message": "Login successful",
            "token": token,
            "user": {
                "id": user.id,
                "username": user.username,
                "email": user.email
            }
        })

    except SQLAlchemyError:

        db.session.rollback()

        app.logger.exception(
            "Login failed"
        )

        return error_response(
            "Database login error",
            500
        )


# ==================================================
# CURRENT USER
# ==================================================

@app.route("/me", methods=["GET"])
@token_required
def get_current_user():

    try:

        user = db.session.get(
            User,
            request.user_id
        )

        if not user:

            return error_response(
                "User not found",
                404
            )

        return jsonify({
            "success": True,
            "user": {
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "created_at": user.created_at.isoformat()
                if user.created_at else None
            }
        })

    except SQLAlchemyError:

        db.session.rollback()

        app.logger.exception(
            "User retrieval failed"
        )

        return error_response(
            "Unable to retrieve user",
            500
        )


# ==================================================
# BMI CALCULATOR
# ==================================================

@app.route("/bmi", methods=["POST"])
@token_required
def calculate_bmi():

    data = get_json_data()

    try:

        weight = float(data.get("weight", 0))
        height = float(data.get("height", 0))

        if not all([
            math.isfinite(weight),
            math.isfinite(height)
        ]):
            raise ValueError

        if not (0 < weight <= 500):
            raise ValueError

        if not (0 < height <= 300):
            raise ValueError

        height_m = height / 100

        bmi = weight / (height_m ** 2)

        if bmi < 18.5:
            category = "Underweight"

        elif bmi < 25:
            category = "Normal weight"

        elif bmi < 30:
            category = "Overweight"

        else:
            category = "Obese"

        return jsonify({
            "success": True,
            "bmi": round(bmi, 2),
            "category": category
        })

    except (ValueError, TypeError):

        return error_response(
            "Invalid height or weight"
        )


# ==================================================
# CALORIE CALCULATOR
# ==================================================

@app.route("/calories", methods=["POST"])
@token_required
def calculate_calories():

    data = get_json_data()

    try:

        weight = float(data.get("weight", 0))
        height = float(data.get("height", 0))
        age = int(data.get("age", 0))

        gender = str(
            data.get("gender", "")
        ).lower()

        activity = float(
            data.get("activity", 1.2)
        )

        if not all([
            math.isfinite(weight),
            math.isfinite(height),
            math.isfinite(activity)
        ]):
            raise ValueError

        if not (0 < weight <= 500):
            raise ValueError

        if not (0 < height <= 300):
            raise ValueError

        if not (1 <= age <= 120):
            raise ValueError

        if gender not in ["male", "female"]:
            raise ValueError

        if activity not in [
            1.2,
            1.375,
            1.55,
            1.725,
            1.9
        ]:
            raise ValueError

        if gender == "male":

            bmr = (
                10 * weight
                + 6.25 * height
                - 5 * age
                + 5
            )

        else:

            bmr = (
                10 * weight
                + 6.25 * height
                - 5 * age
                - 161
            )

        daily_calories = bmr * activity

        return jsonify({
            "success": True,
            "bmr": round(bmr),
            "daily_calories": round(daily_calories)
        })

    except (ValueError, TypeError):

        return error_response(
            "Invalid calculator inputs"
        )


# ==================================================
# ADD WORKOUT
# ==================================================

@app.route("/workouts", methods=["POST"])
@token_required
def add_workout():

    data = get_json_data()

    exercise = str(
        data.get("exercise", "")
    ).strip()

    try:

        duration = int(
            data.get("duration", 0)
        )

        calories = int(
            data.get("calories", 0)
        )

        if not exercise or len(exercise) > 150:
            raise ValueError

        if duration <= 0 or calories < 0:
            raise ValueError

        workout = Workout(
            user_id=request.user_id,
            exercise=exercise,
            duration=duration,
            calories=calories
        )

        db.session.add(workout)
        db.session.commit()

        return jsonify({
            "success": True,
            "message": "Workout added successfully",
            "workout_id": workout.id
        }), 201

    except (ValueError, TypeError):

        db.session.rollback()

        return error_response(
            "Invalid workout details"
        )

    except SQLAlchemyError:

        db.session.rollback()

        app.logger.exception(
            "Add workout failed"
        )

        return error_response(
            "Unable to add workout",
            500
        )


# ==================================================
# GET WORKOUTS
# ==================================================

@app.route("/workouts", methods=["GET"])
@token_required
def get_workouts():

    try:

        workouts = Workout.query.filter_by(
            user_id=request.user_id
        ).order_by(
            Workout.date.desc()
        ).all()

        return jsonify({
            "success": True,
            "workouts": [
                {
                    "id": workout.id,
                    "exercise": workout.exercise,
                    "duration": workout.duration,
                    "calories": workout.calories,
                    "date": workout.date.isoformat()
                    if workout.date else None
                }
                for workout in workouts
            ]
        })

    except SQLAlchemyError:

        db.session.rollback()

        app.logger.exception(
            "Get workouts failed"
        )

        return error_response(
            "Unable to retrieve workouts",
            500
        )


# ==================================================
# UPDATE WORKOUT
# ==================================================

@app.route("/workouts/<int:workout_id>", methods=["PUT"])
@token_required
def update_workout(workout_id):

    try:

        workout = Workout.query.filter_by(
            id=workout_id,
            user_id=request.user_id
        ).first()

        if not workout:

            return error_response(
                "Workout not found",
                404
            )

        data = get_json_data()

        if "exercise" in data:

            exercise = str(
                data["exercise"]
            ).strip()

            if not exercise or len(exercise) > 150:
                raise ValueError

            workout.exercise = exercise

        if "duration" in data:

            workout.duration = int(
                data["duration"]
            )

        if "calories" in data:

            workout.calories = int(
                data["calories"]
            )

        if workout.duration <= 0:
            raise ValueError

        if workout.calories < 0:
            raise ValueError

        db.session.commit()

        return jsonify({
            "success": True,
            "message": "Workout updated successfully"
        })

    except (ValueError, TypeError):

        db.session.rollback()

        return error_response(
            "Invalid workout details"
        )

    except SQLAlchemyError:

        db.session.rollback()

        app.logger.exception(
            "Update workout failed"
        )

        return error_response(
            "Unable to update workout",
            500
        )


# ==================================================
# DELETE WORKOUT
# ==================================================

@app.route("/workouts/<int:workout_id>", methods=["DELETE"])
@token_required
def delete_workout(workout_id):

    try:

        workout = Workout.query.filter_by(
            id=workout_id,
            user_id=request.user_id
        ).first()

        if not workout:

            return error_response(
                "Workout not found",
                404
            )

        db.session.delete(workout)
        db.session.commit()

        return jsonify({
            "success": True,
            "message": "Workout deleted successfully"
        })

    except SQLAlchemyError:

        db.session.rollback()

        app.logger.exception(
            "Delete workout failed"
        )

        return error_response(
            "Unable to delete workout",
            500
        )


# ==================================================
# DATABASE INITIALIZATION
# ==================================================

@app.route("/init-db", methods=["POST"])
def initialize_database():

    # Protect this endpoint with a private setup key.
    setup_key = os.getenv("SETUP_KEY")

    supplied_key = request.headers.get(
        "X-Setup-Key", ""
    )

    if not setup_key or supplied_key != setup_key:

        return error_response(
            "Unauthorized database initialization",
            401
        )

    try:

        with app.app_context():

            with db.engine.connect() as connection:

                connection.execute(text("SELECT 1"))

            db.create_all()

        app.logger.info(
            "TiDB tables initialized successfully."
        )

        return jsonify({
            "success": True,
            "message": "Database tables initialized successfully"
        })

    except SQLAlchemyError:

        app.logger.exception(
            "Database initialization failed"
        )

        return error_response(
            "Database initialization failed",
            500
        )


# ==================================================
# VERCEL ENTRY POINT
# ==================================================

# Vercel detects the Flask application using:
# app = Flask(__name__)
#
# Do not run app.run() on Vercel.


# ==================================================
# LOCAL DEVELOPMENT SERVER
# ==================================================

if __name__ == "__main__":

    app.run(
        host="127.0.0.1",
        port=int(os.getenv("PORT", "5000")),
        debug=False
    )
