
import os
import logging
from datetime import date, datetime
from urllib.parse import quote_plus

import bcrypt

from flask import (
    Flask,
    request,
    jsonify,
    session,
    redirect,
    url_for
)

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text, inspect
from sqlalchemy.exc import IntegrityError


# =====================================================
# APP CONFIGURATION
# =====================================================

app = Flask(__name__)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app.secret_key = os.environ.get(
    "SECRET_KEY",
    "development-secret-key-change-this"
)

database_url = os.environ.get("DATABASE_URL")

is_vercel = (
    os.environ.get("VERCEL") == "1"
    or bool(os.environ.get("VERCEL_ENV"))
)

if is_vercel and not database_url:
    raise RuntimeError("DATABASE_URL is missing in Vercel environment variables.")

if database_url:
    if database_url.startswith("mysql://"):
        database_url = database_url.replace(
            "mysql://",
            "mysql+pymysql://",
            1
        )

    if not database_url.startswith("mysql+pymysql://"):
        raise RuntimeError(
            "DATABASE_URL must use mysql+pymysql://"
        )

    app.config["SQLALCHEMY_DATABASE_URI"] = database_url

    connect_args = {
        "ssl_verify_cert": True,
        "ssl_verify_identity": True
    }

else:
    # Local development only
    app.config["SQLALCHEMY_DATABASE_URI"] = (
        "sqlite:///local_dev.db"
    )
    connect_args = {}

app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
    "pool_pre_ping": True,
    "pool_recycle": 280,
    "pool_size": 1,
    "max_overflow": 0,
    "connect_args": connect_args
}

db = SQLAlchemy(app)


# =====================================================
# DATABASE MODELS
# =====================================================

class User(db.Model):

    __tablename__ = "users"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    username = db.Column(
        db.String(20),
        unique=True,
        nullable=False,
        index=True
    )

    password = db.Column(
        db.LargeBinary,
        nullable=False
    )

    weight = db.Column(
        db.Float,
        nullable=True
    )

    height = db.Column(
        db.Float,
        nullable=True
    )

    created_at = db.Column(
        db.DateTime,
        server_default=db.func.current_timestamp()
    )

    exercises = db.relationship(
        "Exercise",
        backref="user",
        lazy=True,
        cascade="all, delete-orphan"
    )


class Exercise(db.Model):

    __tablename__ = "exercises"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    date = db.Column(
        db.String(10),
        nullable=False,
        index=True
    )

    exercise_type = db.Column(
        db.String(80),
        nullable=False
    )

    intensity = db.Column(
        db.String(20),
        nullable=False
    )

    duration = db.Column(
        db.Integer,
        nullable=False
    )

    calories = db.Column(
        db.Float,
        nullable=False,
        default=0
    )

    notes = db.Column(
        db.Text,
        nullable=True
    )

    bmi = db.Column(
        db.Float,
        nullable=True
    )

    weight = db.Column(
        db.Float,
        nullable=True
    )

    height = db.Column(
        db.Float,
        nullable=True
    )

    created_at = db.Column(
        db.DateTime,
        server_default=db.func.current_timestamp()
    )


# =====================================================
# DATABASE INITIALIZATION
# =====================================================

def initialize_database():

    try:
        with app.app_context():

            db.create_all()

            inspector = inspect(db.engine)
            tables = inspector.get_table_names()

            logger.info("Database initialized.")
            logger.info("Available tables: %s", tables)

            required_tables = ["users", "exercises"]
            missing_tables = [
                table for table in required_tables
                if table not in tables
            ]

            if missing_tables:
                raise RuntimeError(
                    f"Missing database tables: {missing_tables}"
                )

    except Exception:
        logger.exception("Database initialization failed.")
        raise


# =====================================================
# HELPER FUNCTIONS
# =====================================================

def get_current_user():

    user_id = session.get("user_id")

    if not user_id:
        return None

    return db.session.get(User, user_id)


def calculate_bmi(weight, height):

    try:
        weight = float(weight)
        height = float(height)

        if weight <= 0 or height <= 0:
            return None

        # Height is entered in centimeters
        height_meters = height / 100

        return round(
            weight / (height_meters ** 2),
            2
        )

    except (TypeError, ValueError, ZeroDivisionError):
        return None


def exercise_to_dict(exercise):

    return {
        "id": exercise.id,
        "user_id": exercise.user_id,
        "date": exercise.date,
        "exercise_type": exercise.exercise_type,
        "intensity": exercise.intensity,
        "duration": exercise.duration,
        "calories": exercise.calories,
        "notes": exercise.notes,
        "bmi": exercise.bmi,
        "weight": exercise.weight,
        "height": exercise.height,
        "created_at": (
            exercise.created_at.isoformat()
            if exercise.created_at else None
        )
    }


def login_required():

    user = get_current_user()

    if not user:
        return None

    return user


# =====================================================
# HOME
# =====================================================

@app.route("/")
def home():

    if session.get("user_id"):
        return redirect(url_for("dashboard"))

    return jsonify({
        "message": "FitTrack API is running",
        "status": "ok"
    })


# =====================================================
# HEALTH CHECK
# =====================================================

@app.route("/health")
def health():

    try:
        db.session.execute(text("SELECT 1"))

        inspector = inspect(db.engine)
        tables = inspector.get_table_names()

        required_tables = ["users", "exercises"]

        missing_tables = [
            table for table in required_tables
            if table not in tables
        ]

        if missing_tables:
            return jsonify({
                "status": "error",
                "database": "connected",
                "missing_tables": missing_tables,
                "tables": tables
            }), 500

        return jsonify({
            "status": "ok",
            "database": "connected",
            "database_type": db.engine.dialect.name,
            "database_name": db.engine.url.database,
            "tables": tables
        }), 200

    except Exception:
        logger.exception("Health check failed.")

        return jsonify({
            "status": "error",
            "database": "unavailable"
        }), 503

    finally:
        db.session.remove()


# =====================================================
# REGISTER
# =====================================================

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "GET":
        return jsonify({
            "message": "Send POST request to register."
        })

    data = request.get_json(silent=True) or request.form

    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))

    if not username or not password:
        return jsonify({
            "error": "Username and password are required."
        }), 400

    if len(username) > 20:
        return jsonify({
            "error": "Username must not exceed 20 characters."
        }), 400

    if len(password) < 6:
        return jsonify({
            "error": "Password must be at least 6 characters."
        }), 400

    existing_user = User.query.filter_by(
        username=username
    ).first()

    if existing_user:
        return jsonify({
            "error": "Username already exists."
        }), 409

    hashed_password = bcrypt.hashpw(
        password.encode("utf-8"),
        bcrypt.gensalt()
    )

    user = User(
        username=username,
        password=hashed_password
    )

    try:
        db.session.add(user)
        db.session.commit()

        return jsonify({
            "message": "Registration successful.",
            "user": {
                "id": user.id,
                "username": user.username
            }
        }), 201

    except IntegrityError:
        db.session.rollback()

        return jsonify({
            "error": "Username already exists."
        }), 409

    except Exception:
        db.session.rollback()
        logger.exception("Registration failed.")

        return jsonify({
            "error": "Registration failed."
        }), 500


# =====================================================
# LOGIN
# =====================================================

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "GET":
        return jsonify({
            "message": "Send POST request to login."
        })

    data = request.get_json(silent=True) or request.form

    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))

    if not username or not password:
        return jsonify({
            "error": "Username and password are required."
        }), 400

    user = User.query.filter_by(
        username=username
    ).first()

    if not user:
        return jsonify({
            "error": "Invalid username or password."
        }), 401

    try:
        password_valid = bcrypt.checkpw(
            password.encode("utf-8"),
            bytes(user.password)
        )
    except Exception:
        password_valid = False

    if not password_valid:
        return jsonify({
            "error": "Invalid username or password."
        }), 401

    session.clear()
    session["user_id"] = user.id

    return jsonify({
        "message": "Login successful.",
        "user": {
            "id": user.id,
            "username": user.username
        }
    }), 200


# =====================================================
# LOGOUT
# =====================================================

@app.route("/logout", methods=["GET", "POST"])
def logout():

    session.clear()

    return jsonify({
        "message": "Logout successful."
    })


# =====================================================
# CURRENT USER PROFILE
# =====================================================

@app.route("/profile", methods=["GET", "PUT", "POST"])
def profile():

    user = login_required()

    if not user:
        return jsonify({
            "error": "Please login first."
        }), 401

    if request.method == "GET":

        return jsonify({
            "id": user.id,
            "username": user.username,
            "weight": user.weight,
            "height": user.height,
            "bmi": calculate_bmi(
                user.weight,
                user.height
            )
        })

    data = request.get_json(silent=True) or request.form

    try:
        if data.get("weight") not in (None, ""):
            user.weight = float(data.get("weight"))

        if data.get("height") not in (None, ""):
            user.height = float(data.get("height"))

        if user.weight is not None and user.weight <= 0:
            return jsonify({"error": "Invalid weight."}), 400

        if user.height is not None and user.height <= 0:
            return jsonify({"error": "Invalid height."}), 400

        db.session.commit()

        return jsonify({
            "message": "Profile updated.",
            "weight": user.weight,
            "height": user.height,
            "bmi": calculate_bmi(
                user.weight,
                user.height
            )
        })

    except (ValueError, TypeError):
        db.session.rollback()

        return jsonify({
            "error": "Weight and height must be valid numbers."
        }), 400

    except Exception:
        db.session.rollback()
        logger.exception("Profile update failed.")

        return jsonify({
            "error": "Profile update failed."
        }), 500


# =====================================================
# DASHBOARD
# =====================================================

@app.route("/dashboard")
def dashboard():

    user = login_required()

    if not user:
        return jsonify({
            "error": "Please login first."
        }), 401

    exercises = Exercise.query.filter_by(
        user_id=user.id
    ).order_by(
        Exercise.id.desc()
    ).all()

    total_workouts = len(exercises)

    total_duration = sum(
        exercise.duration for exercise in exercises
    )

    total_calories = sum(
        exercise.calories for exercise in exercises
    )

    return jsonify({
        "user": user.username,
        "total_workouts": total_workouts,
        "total_duration": total_duration,
        "total_calories": round(total_calories, 2),
        "bmi": calculate_bmi(
            user.weight,
            user.height
        ),
        "exercises": [
            exercise_to_dict(exercise)
            for exercise in exercises
        ]
    })


# =====================================================
# EXERCISES - GET ALL / ADD
# =====================================================

@app.route("/exercises", methods=["GET", "POST"])
def exercises():

    user = login_required()

    if not user:
        return jsonify({
            "error": "Please login first."
        }), 401

    if request.method == "GET":

        records = Exercise.query.filter_by(
            user_id=user.id
        ).order_by(
            Exercise.id.desc()
        ).all()

        return jsonify([
            exercise_to_dict(record)
            for record in records
        ])

    data = request.get_json(silent=True) or request.form

    required_fields = [
        "date",
        "exercise_type",
        "intensity",
        "duration"
    ]

    for field in required_fields:
        if data.get(field) in (None, ""):
            return jsonify({
                "error": f"{field} is required."
            }), 400

    try:
        duration = int(data.get("duration"))

        if duration <= 0:
            return jsonify({
                "error": "Duration must be greater than zero."
            }), 400

        workout_date = str(data.get("date"))

        # Validate ISO date
        datetime.strptime(workout_date, "%Y-%m-%d")

        weight = (
            float(data.get("weight"))
            if data.get("weight") not in (None, "")
            else user.weight
        )

        height = (
            float(data.get("height"))
            if data.get("height") not in (None, "")
            else user.height
        )

        calories = float(data.get("calories") or 0)

        if calories < 0:
            return jsonify({
                "error": "Calories cannot be negative."
            }), 400

        exercise = Exercise(
            user_id=user.id,
            date=workout_date,
            exercise_type=str(data.get("exercise_type")).strip(),
            intensity=str(data.get("intensity")).strip(),
            duration=duration,
            calories=calories,
            notes=data.get("notes"),
            weight=weight,
            height=height,
            bmi=calculate_bmi(weight, height)
        )

        db.session.add(exercise)
        db.session.commit()

        return jsonify({
            "message": "Exercise added successfully.",
            "exercise": exercise_to_dict(exercise)
        }), 201

    except (ValueError, TypeError):
        db.session.rollback()

        return jsonify({
            "error": "Invalid exercise data."
        }), 400

    except Exception:
        db.session.rollback()
        logger.exception("Adding exercise failed.")

        return jsonify({
            "error": "Unable to add exercise."
        }), 500


# =====================================================
# EXERCISE - GET / UPDATE / DELETE ONE
# =====================================================

@app.route(
    "/exercises/<int:exercise_id>",
    methods=["GET", "PUT", "PATCH", "DELETE"]
)
def exercise_detail(exercise_id):

    user = login_required()

    if not user:
        return jsonify({
            "error": "Please login first."
        }), 401

    exercise = Exercise.query.filter_by(
        id=exercise_id,
        user_id=user.id
    ).first()

    if not exercise:
        return jsonify({
            "error": "Exercise not found."
        }), 404

    if request.method == "GET":
        return jsonify(exercise_to_dict(exercise))

    if request.method == "DELETE":

        try:
            db.session.delete(exercise)
            db.session.commit()

            return jsonify({
                "message": "Exercise deleted successfully."
            })

        except Exception:
            db.session.rollback()
            logger.exception("Deleting exercise failed.")

            return jsonify({
                "error": "Unable to delete exercise."
            }), 500

    data = request.get_json(silent=True) or request.form

    try:
        if data.get("date") not in (None, ""):
            workout_date = str(data.get("date"))
            datetime.strptime(workout_date, "%Y-%m-%d")
            exercise.date = workout_date

        if data.get("exercise_type") not in (None, ""):
            exercise.exercise_type = str(
                data.get("exercise_type")
            ).strip()

        if data.get("intensity") not in (None, ""):
            exercise.intensity = str(
                data.get("intensity")
            ).strip()

        if data.get("duration") not in (None, ""):
            exercise.duration = int(data.get("duration"))

            if exercise.duration <= 0:
                return jsonify({
                    "error": "Duration must be greater than zero."
                }), 400

        if data.get("calories") not in (None, ""):
            exercise.calories = float(data.get("calories"))

            if exercise.calories < 0:
                return jsonify({
                    "error": "Calories cannot be negative."
                }), 400

        if "notes" in data:
            exercise.notes = data.get("notes")

        if data.get("weight") not in (None, ""):
            exercise.weight = float(data.get("weight"))

        if data.get("height") not in (None, ""):
            exercise.height = float(data.get("height"))

        exercise.bmi = calculate_bmi(
            exercise.weight,
            exercise.height
        )

        db.session.commit()

        return jsonify({
            "message": "Exercise updated successfully.",
            "exercise": exercise_to_dict(exercise)
        })

    except (ValueError, TypeError):
        db.session.rollback()

        return jsonify({
            "error": "Invalid exercise data."
        }), 400

    except Exception:
        db.session.rollback()
        logger.exception("Updating exercise failed.")

        return jsonify({
            "error": "Unable to update exercise."
        }), 500


# =====================================================
# DATABASE TABLE INITIALIZATION
# =====================================================

# Create tables when the application starts.
# Existing tables and data are not deleted by create_all().
initialize_database()


# =====================================================
# LOCAL DEVELOPMENT
# =====================================================

if __name__ == "__main__":

    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=False
    )
