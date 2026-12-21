
import os
from datetime import datetime, timedelta
from functools import wraps

import jwt
import pymysql
from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import URL, text
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.security import generate_password_hash, check_password_hash


# =====================================
# FLASK CONFIGURATION
# =====================================

app = Flask(__name__)

app.config["SECRET_KEY"] = os.getenv(
    "SECRET_KEY", "change-this-secret-key"
)

app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

# =====================================
# TIDB CLOUD CONFIGURATION
# =====================================

DB_HOST = os.getenv("DB_HOST")
DB_PORT = int(os.getenv("DB_PORT", "4000"))
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_NAME = os.getenv("DB_NAME", "fitness_tracker")

if all([DB_HOST, DB_USER, DB_PASSWORD, DB_NAME]):

    database_url = URL.create(
        drivername="mysql+pymysql",
        username=DB_USER,
        password=DB_PASSWORD,
        host=DB_HOST,
        port=DB_PORT,
        database=DB_NAME,
        query={"ssl_verify_cert": "true"}
    )

    app.config["SQLALCHEMY_DATABASE_URI"] = database_url

else:
    app.config["SQLALCHEMY_DATABASE_URI"] = None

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


# =====================================
# DATABASE MODELS
# =====================================

class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), unique=True, nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)
    created_at = db.Column(
        db.DateTime, default=datetime.utcnow
    )


class Workout(db.Model):
    __tablename__ = "workouts"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False
    )
    exercise = db.Column(db.String(150), nullable=False)
    duration = db.Column(db.Integer, nullable=False)
    calories = db.Column(db.Integer, default=0)
    date = db.Column(
        db.DateTime, default=datetime.utcnow
    )


# =====================================
# JWT AUTHENTICATION
# =====================================

def token_required(func):

    @wraps(func)
    def decorated(*args, **kwargs):

        auth_header = request.headers.get("Authorization")

        if not auth_header:
            return jsonify({"error": "Authorization token required"}), 401

        parts = auth_header.split()

        if len(parts) != 2 or parts[0].lower() != "bearer":
            return jsonify({"error": "Invalid authorization header"}), 401

        token = parts[1]

        try:
            decoded = jwt.decode(
                token,
                app.config["SECRET_KEY"],
                algorithms=["HS256"]
            )

            request.user_id = decoded["user_id"]

        except jwt.ExpiredSignatureError:
            return jsonify({"error": "Token expired"}), 401

        except jwt.InvalidTokenError:
            return jsonify({"error": "Invalid token"}), 401

        return func(*args, **kwargs)

    return decorated


# =====================================
# HOME
# =====================================

@app.route("/", methods=["GET"])
def home():

    return jsonify({
        "message": "FitTrack API is running",
        "status": "online",
        "database": "TiDB Cloud"
    })


# =====================================
# DATABASE HEALTH CHECK
# =====================================

@app.route("/health", methods=["GET"])
def health():

    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        return jsonify({
            "status": "error",
            "message": "Database environment variables are missing"
        }), 500

    try:
        with db.engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return jsonify({
            "status": "success",
            "database": "Connected to TiDB Cloud"
        })

    except SQLAlchemyError:
        app.logger.exception("Database health check failed")

        return jsonify({
            "status": "error",
            "message": "Database connection failed"
        }), 503


# =====================================
# REGISTER
# =====================================

@app.route("/register", methods=["POST"])
def register():

    data = request.get_json(silent=True) or {}

    username = data.get("username", "").strip()
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not username or not email or not password:
        return jsonify({
            "error": "All fields are required"
        }), 400

    if len(password) < 8:
        return jsonify({
            "error": "Password must be at least 8 characters"
        }), 400

    try:

        existing = User.query.filter(
            (User.username == username) |
            (User.email == email)
        ).first()

        if existing:
            return jsonify({
                "error": "Username or email already exists"
            }), 409

        user = User(
            username=username,
            email=email,
            password=generate_password_hash(password)
        )

        db.session.add(user)
        db.session.commit()

        return jsonify({
            "message": "Registration successful",
            "user": {
                "id": user.id,
                "username": user.username,
                "email": user.email
            }
        }), 201

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Registration failed")

        return jsonify({
            "error": "Registration failed. Check database connection."
        }), 500


# =====================================
# LOGIN
# =====================================

@app.route("/login", methods=["POST"])
def login():

    data = request.get_json(silent=True) or {}

    username = data.get("username", "").strip()
    password = data.get("password", "")

    if not username or not password:
        return jsonify({
            "error": "Username and password required"
        }), 400

    try:

        user = User.query.filter_by(
            username=username
        ).first()

        if not user or not check_password_hash(
            user.password, password
        ):
            return jsonify({
                "error": "Invalid username or password"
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
            "message": "Login successful",
            "token": token,
            "user": {
                "id": user.id,
                "username": user.username,
                "email": user.email
            }
        })

    except SQLAlchemyError:
        app.logger.exception("Login failed")

        return jsonify({
            "error": "Database error"
        }), 500


# =====================================
# CURRENT USER
# =====================================

@app.route("/me", methods=["GET"])
@token_required
def current_user():

    user = db.session.get(User, request.user_id)

    if not user:
        return jsonify({"error": "User not found"}), 404

    return jsonify({
        "id": user.id,
        "username": user.username,
        "email": user.email
    })


# =====================================
# BMI CALCULATOR
# =====================================

@app.route("/bmi", methods=["POST"])
@token_required
def calculate_bmi():

    data = request.get_json(silent=True) or {}

    try:
        weight = float(data.get("weight", 0))
        height = float(data.get("height", 0))

        if weight <= 0 or height <= 0:
            raise ValueError()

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
            "bmi": round(bmi, 2),
            "category": category
        })

    except (ValueError, TypeError, ZeroDivisionError):
        return jsonify({
            "error": "Provide valid weight in kg and height in cm"
        }), 400


# =====================================
# CALORIE CALCULATOR
# =====================================

@app.route("/calories", methods=["POST"])
@token_required
def calculate_calories():

    data = request.get_json(silent=True) or {}

    try:
        weight = float(data.get("weight", 0))
        height = float(data.get("height", 0))
        age = int(data.get("age", 0))
        gender = data.get("gender", "").lower()
        activity = float(data.get("activity", 1.2))

        if weight <= 0 or height <= 0 or age <= 0:
            raise ValueError()

        if gender not in ("male", "female"):
            return jsonify({
                "error": "Gender must be male or female"
            }), 400

        if activity not in (1.2, 1.375, 1.55, 1.725, 1.9):
            return jsonify({
                "error": "Invalid activity level"
            }), 400

        if gender == "male":
            bmr = 10 * weight + 6.25 * height - 5 * age + 5
        else:
            bmr = 10 * weight + 6.25 * height - 5 * age - 161

        calories = bmr * activity

        return jsonify({
            "bmr": round(bmr),
            "daily_calories": round(calories)
        })

    except (ValueError, TypeError):
        return jsonify({
            "error": "Invalid calculator inputs"
        }), 400


# =====================================
# ADD WORKOUT
# =====================================

@app.route("/workouts", methods=["POST"])
@token_required
def add_workout():

    data = request.get_json(silent=True) or {}

    exercise = data.get("exercise", "").strip()

    try:
        duration = int(data.get("duration", 0))
        calories = int(data.get("calories", 0))

        if not exercise or duration <= 0 or calories < 0:
            raise ValueError()

        workout = Workout(
            user_id=request.user_id,
            exercise=exercise,
            duration=duration,
            calories=calories
        )

        db.session.add(workout)
        db.session.commit()

        return jsonify({
            "message": "Workout added",
            "id": workout.id
        }), 201

    except (ValueError, TypeError):
        return jsonify({
            "error": "Invalid workout details"
        }), 400

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Add workout failed")

        return jsonify({
            "error": "Could not save workout"
        }), 500


# =====================================
# GET WORKOUTS
# =====================================

@app.route("/workouts", methods=["GET"])
@token_required
def get_workouts():

    workouts = Workout.query.filter_by(
        user_id=request.user_id
    ).order_by(Workout.date.desc()).all()

    return jsonify([
        {
            "id": w.id,
            "exercise": w.exercise,
            "duration": w.duration,
            "calories": w.calories,
            "date": w.date.isoformat()
        }
        for w in workouts
    ])


# =====================================
# UPDATE WORKOUT
# =====================================

@app.route("/workouts/<int:workout_id>", methods=["PUT"])
@token_required
def update_workout(workout_id):

    workout = Workout.query.filter_by(
        id=workout_id,
        user_id=request.user_id
    ).first()

    if not workout:
        return jsonify({"error": "Workout not found"}), 404

    data = request.get_json(silent=True) or {}

    try:
        if "exercise" in data:
            workout.exercise = data["exercise"].strip()

        if "duration" in data:
            workout.duration = int(data["duration"])

        if "calories" in data:
            workout.calories = int(data["calories"])

        if workout.duration <= 0 or workout.calories < 0:
            raise ValueError()

        db.session.commit()

        return jsonify({"message": "Workout updated"})

    except (ValueError, TypeError, AttributeError):
        db.session.rollback()

        return jsonify({
            "error": "Invalid workout details"
        }), 400

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Update workout failed")

        return jsonify({"error": "Update failed"}), 500


# =====================================
# DELETE WORKOUT
# =====================================

@app.route("/workouts/<int:workout_id>", methods=["DELETE"])
@token_required
def delete_workout(workout_id):

    workout = Workout.query.filter_by(
        id=workout_id,
        user_id=request.user_id
    ).first()

    if not workout:
        return jsonify({"error": "Workout not found"}), 404

    try:
        db.session.delete(workout)
        db.session.commit()

        return jsonify({"message": "Workout deleted"})

    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Delete workout failed")

        return jsonify({"error": "Delete failed"}), 500


# =====================================
# INITIALIZE DATABASE
# =====================================

def initialize_database():

    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        app.logger.error("Missing TiDB environment variables")
        return

    try:
        with app.app_context():
            db.create_all()
            app.logger.info("Database tables initialized")

    except SQLAlchemyError:
        app.logger.exception("Database initialization failed")


# =====================================
# VERCEL ENTRY POINT
# =====================================

initialize_database()


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", 5000)),
        debug=False
    )
