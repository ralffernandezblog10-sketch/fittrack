
import os
import logging
from datetime import datetime, timedelta
from functools import wraps

import jwt

from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy

from sqlalchemy import URL, text
from sqlalchemy.exc import SQLAlchemyError

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)


# ==========================================
# APPLICATION CONFIGURATION
# ==========================================

app = Flask(__name__)

logging.basicConfig(level=logging.INFO)

app.config["SECRET_KEY"] = os.getenv("SECRET_KEY")

if not app.config["SECRET_KEY"]:
    raise RuntimeError("SECRET_KEY environment variable is missing")


# ==========================================
# TIDB CLOUD DATABASE CONFIGURATION
# ==========================================

DB_HOST = os.getenv("DB_HOST")
DB_PORT = int(os.getenv("DB_PORT", "4000"))
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_NAME = os.getenv("DB_NAME", "fitness_tracker")

required_variables = [
    DB_HOST,
    DB_USER,
    DB_PASSWORD,
    DB_NAME
]

if not all(required_variables):
    raise RuntimeError(
        "Missing database environment variables. "
        "Check DB_HOST, DB_USER, DB_PASSWORD and DB_NAME."
    )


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

app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
    "pool_pre_ping": True,
    "pool_recycle": 280,
    "pool_size": 2,
    "max_overflow": 0,
    "connect_args": {
        "connect_timeout": 15
    }
}

db = SQLAlchemy(app)


# ==========================================
# DATABASE MODELS
# ==========================================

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


class Workout(db.Model):

    __tablename__ = "workouts"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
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
        default=0
    )

    date = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )


# ==========================================
# JWT AUTHENTICATION
# ==========================================

def token_required(function):

    @wraps(function)
    def decorated(*args, **kwargs):

        authorization = request.headers.get(
            "Authorization"
        )

        if not authorization:
            return jsonify({
                "success": False,
                "message": "Authorization token required"
            }), 401

        parts = authorization.split()

        if len(parts) != 2 or parts[0].lower() != "bearer":
            return jsonify({
                "success": False,
                "message": "Invalid authorization header"
            }), 401

        token = parts[1]

        try:

            decoded = jwt.decode(
                token,
                app.config["SECRET_KEY"],
                algorithms=["HS256"]
            )

            request.user_id = decoded["user_id"]

        except jwt.ExpiredSignatureError:

            return jsonify({
                "success": False,
                "message": "Token expired"
            }), 401

        except jwt.InvalidTokenError:

            return jsonify({
                "success": False,
                "message": "Invalid token"
            }), 401

        return function(*args, **kwargs)

    return decorated


# ==========================================
# HOME ROUTE
# ==========================================

@app.route("/", methods=["GET"])
def home():

    return jsonify({
        "success": True,
        "message": "FitTrack API is running",
        "status": "online"
    })


# ==========================================
# DATABASE HEALTH CHECK
# ==========================================

@app.route("/health", methods=["GET"])
def health():

    try:

        with db.engine.connect() as connection:

            connection.execute(
                text("SELECT 1")
            )

        return jsonify({
            "success": True,
            "database": "Connected to TiDB Cloud",
            "status": "healthy"
        }), 200

    except SQLAlchemyError:

        app.logger.exception(
            "TiDB connection failed"
        )

        return jsonify({
            "success": False,
            "database": "Disconnected",
            "message": "Unable to connect to database"
        }), 503


# ==========================================
# REGISTER USER
# ==========================================

@app.route("/register", methods=["POST"])
def register():

    data = request.get_json(silent=True) or {}

    username = str(
        data.get("username", "")
    ).strip()

    email = str(
        data.get("email", "")
    ).strip().lower()

    password = data.get("password", "")

    if not username or not email or not password:

        return jsonify({
            "success": False,
            "message": "All fields are required"
        }), 400

    if len(password) < 8:

        return jsonify({
            "success": False,
            "message": "Password must be at least 8 characters"
        }), 400

    try:

        existing_user = User.query.filter(
            (User.username == username) |
            (User.email == email)
        ).first()

        if existing_user:

            return jsonify({
                "success": False,
                "message": "Username or email already exists"
            }), 409

        new_user = User(
            username=username,
            email=email,
            password=generate_password_hash(password)
        )

        db.session.add(new_user)
        db.session.commit()

        return jsonify({
            "success": True,
            "message": "Registration successful",
            "user": {
                "id": new_user.id,
                "username": new_user.username,
                "email": new_user.email
            }
        }), 201

    except SQLAlchemyError:

        db.session.rollback()

        app.logger.exception(
            "Registration error"
        )

        return jsonify({
            "success": False,
            "message": "Database registration error"
        }), 500


# ==========================================
# LOGIN USER
# ==========================================

@app.route("/login", methods=["POST"])
def login():

    data = request.get_json(silent=True) or {}

    username = str(
        data.get("username", "")
    ).strip()

    password = data.get("password", "")

    if not username or not password:

        return jsonify({
            "success": False,
            "message": "Username and password required"
        }), 400

    try:

        user = User.query.filter_by(
            username=username
        ).first()

        if not user:

            return jsonify({
                "success": False,
                "message": "Invalid username or password"
            }), 401

        if not check_password_hash(
            user.password,
            password
        ):

            return jsonify({
                "success": False,
                "message": "Invalid username or password"
            }), 401

        token = jwt.encode(
            {
                "user_id": user.id,
                "exp": datetime.utcnow() + timedelta(days=7)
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

        app.logger.exception(
            "Login database error"
        )

        return jsonify({
            "success": False,
            "message": "Database error"
        }), 500


# ==========================================
# CURRENT USER
# ==========================================

@app.route("/me", methods=["GET"])
@token_required
def get_current_user():

    user = db.session.get(
        User,
        request.user_id
    )

    if not user:

        return jsonify({
            "success": False,
            "message": "User not found"
        }), 404

    return jsonify({
        "success": True,
        "user": {
            "id": user.id,
            "username": user.username,
            "email": user.email
        }
    })


# ==========================================
# BMI CALCULATOR
# ==========================================

@app.route("/bmi", methods=["POST"])
@token_required
def calculate_bmi():

    data = request.get_json(silent=True) or {}

    try:

        weight = float(data.get("weight", 0))
        height = float(data.get("height", 0))

        if weight <= 0 or height <= 0:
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

        return jsonify({
            "success": False,
            "message": "Invalid height or weight"
        }), 400


# ==========================================
# CALORIE CALCULATOR
# ==========================================

@app.route("/calories", methods=["POST"])
@token_required
def calculate_calories():

    data = request.get_json(silent=True) or {}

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

        if weight <= 0 or height <= 0 or age <= 0:
            raise ValueError

        if gender not in ["male", "female"]:
            raise ValueError

        if activity not in [
            1.2, 1.375, 1.55, 1.725, 1.9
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

        return jsonify({
            "success": False,
            "message": "Invalid calculator inputs"
        }), 400


# ==========================================
# ADD WORKOUT
# ==========================================

@app.route("/workouts", methods=["POST"])
@token_required
def add_workout():

    data = request.get_json(silent=True) or {}

    exercise = str(
        data.get("exercise", "")
    ).strip()

    try:

        duration = int(data.get("duration", 0))
        calories = int(data.get("calories", 0))

        if not exercise or duration <= 0 or calories < 0:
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

        return jsonify({
            "success": False,
            "message": "Invalid workout details"
        }), 400

    except SQLAlchemyError:

        db.session.rollback()

        app.logger.exception(
            "Workout insertion failed"
        )

        return jsonify({
            "success": False,
            "message": "Unable to add workout"
        }), 500


# ==========================================
# GET USER WORKOUTS
# ==========================================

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
                }
                for workout in workouts
            ]
        })

    except SQLAlchemyError:

        app.logger.exception(
            "Get workouts failed"
        )

        return jsonify({
            "success": False,
            "message": "Unable to retrieve workouts"
        }), 500


# ==========================================
# UPDATE WORKOUT
# ==========================================

@app.route(
    "/workouts/<int:workout_id>",
    methods=["PUT"]
)
@token_required
def update_workout(workout_id):

    workout = Workout.query.filter_by(
        id=workout_id,
        user_id=request.user_id
    ).first()

    if not workout:

        return jsonify({
            "success": False,
            "message": "Workout not found"
        }), 404

    data = request.get_json(silent=True) or {}

    try:

        if "exercise" in data:
            exercise = str(data["exercise"]).strip()

            if not exercise:
                raise ValueError

            workout.exercise = exercise

        if "duration" in data:
            workout.duration = int(data["duration"])

        if "calories" in data:
            workout.calories = int(data["calories"])

        if workout.duration <= 0 or workout.calories < 0:
            raise ValueError

        db.session.commit()

        return jsonify({
            "success": True,
            "message": "Workout updated successfully"
        })

    except (ValueError, TypeError):

        db.session.rollback()

        return jsonify({
            "success": False,
            "message": "Invalid workout details"
        }), 400

    except SQLAlchemyError:

        db.session.rollback()

        app.logger.exception(
            "Workout update failed"
        )

        return jsonify({
            "success": False,
            "message": "Unable to update workout"
        }), 500


# ==========================================
# DELETE WORKOUT
# ==========================================

@app.route(
    "/workouts/<int:workout_id>",
    methods=["DELETE"]
)
@token_required
def delete_workout(workout_id):

    workout = Workout.query.filter_by(
        id=workout_id,
        user_id=request.user_id
    ).first()

    if not workout:

        return jsonify({
            "success": False,
            "message": "Workout not found"
        }), 404

    try:

        db.session.delete(workout)
        db.session.commit()

        return jsonify({
            "success": True,
            "message": "Workout deleted successfully"
        })

    except SQLAlchemyError:

        db.session.rollback()

        app.logger.exception(
            "Workout deletion failed"
        )

        return jsonify({
            "success": False,
            "message": "Unable to delete workout"
        }), 500


# ==========================================
# DATABASE INITIALIZATION
# ==========================================

def initialize_database():

    try:

        with app.app_context():

            # Verify database connection first.
            with db.engine.connect() as connection:

                connection.execute(
                    text("SELECT 1")
                )

            # Create missing tables.
            db.create_all()

            app.logger.info(
                "TiDB connected. Database initialized."
            )

    except SQLAlchemyError:

        app.logger.exception(
            "Database initialization failed"
        )


# ==========================================
# VERCEL SERVERLESS ENTRY POINT
# ==========================================

initialize_database()


if __name__ == "__main__":

    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", "5000")),
        debug=False
    )
