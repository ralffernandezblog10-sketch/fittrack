
import os
import math
from datetime import date, timedelta

import bcrypt
from flask import (
    Flask, request, redirect, url_for,
    session, flash, render_template_string
)
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

# ==========================================
# FLASK CONFIGURATION
# ==========================================

app = Flask(__name__)

app.secret_key = os.environ.get(
    "SECRET_KEY",
    "change-this-secret-key-in-vercel"
)

# TiDB Cloud connection using separate Vercel Environment Variables.
# Required in Vercel: DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME.
db_host = os.environ.get("DB_HOST", "").strip()
db_port = os.environ.get("DB_PORT", "4000").strip()
db_user = os.environ.get("DB_USER", "").strip()
db_password = os.environ.get("DB_PASSWORD", "")
db_name = os.environ.get("DB_NAME", "").strip()

if all([db_host, db_port, db_user, db_password, db_name]):
    from urllib.parse import quote_plus

    database_url = (
        f"mysql+pymysql://{quote_plus(db_user)}:{quote_plus(db_password)}"
        f"@{db_host}:{db_port}/{quote_plus(db_name)}"
    )
elif os.environ.get("VERCEL"):
    missing = [
        name for name, value in {
            "DB_HOST": db_host,
            "DB_PORT": db_port,
            "DB_USER": db_user,
            "DB_PASSWORD": db_password,
            "DB_NAME": db_name,
        }.items() if not value
    ]
    raise RuntimeError(
        "Missing TiDB environment variable(s): "
        + ", ".join(missing)
        + ". Add them in Vercel Project Settings > Environment Variables."
    )
else:
    # SQLite fallback for local development only.
    database_url = "sqlite:///local_dev.db"

connect_args = {}

if database_url.startswith("mysql"):
    # TiDB Cloud requires TLS. PyMySQL enables SSL certificate verification.
    connect_args = {
        "ssl_verify_cert": True,
        "ssl_verify_identity": True
    }

app.config.update(
    SQLALCHEMY_DATABASE_URI=database_url,
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    SQLALCHEMY_ENGINE_OPTIONS={
        "pool_pre_ping": True,
        "pool_recycle": 280,
        "pool_size": 2,
        "max_overflow": 1,
        "connect_args": connect_args
    },
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=True
)

db = SQLAlchemy(app)

# ==========================================
# EXERCISE DATA
# ==========================================

CALORIE_TABLE = {
    "Running": {"Light": 8, "Moderate": 10, "Vigorous": 14},
    "Walking": {"Light": 2.5, "Moderate": 3.5, "Vigorous": 5},
    "Cycling": {"Light": 4, "Moderate": 7, "Vigorous": 11},
    "Swimming": {"Light": 5, "Moderate": 8, "Vigorous": 11},
    "Yoga": {"Light": 3, "Moderate": 4, "Vigorous": 5},
    "Strength Training": {"Light": 4, "Moderate": 6, "Vigorous": 8},
    "Rowing": {"Light": 4, "Moderate": 7, "Vigorous": 11},
    "HIIT": {"Light": 6, "Moderate": 10, "Vigorous": 15},
    "Pilates": {"Light": 3, "Moderate": 4, "Vigorous": 5},
    "Dancing": {"Light": 4, "Moderate": 6, "Vigorous": 9},
    "Boxing": {"Light": 6, "Moderate": 9, "Vigorous": 13},
    "Football": {"Light": 5, "Moderate": 7, "Vigorous": 10},
    "Basketball": {"Light": 5, "Moderate": 7, "Vigorous": 10},
    "Badminton": {"Light": 4, "Moderate": 5, "Vigorous": 7},
    "Tennis": {"Light": 5, "Moderate": 7, "Vigorous": 9},
    "Volleyball": {"Light": 3, "Moderate": 4, "Vigorous": 6},
    "Jump Rope": {"Light": 8, "Moderate": 10, "Vigorous": 14},
    "Other": {"Light": 3, "Moderate": 5, "Vigorous": 7}
}

INTENSITIES = ["Light", "Moderate", "Vigorous"]

# ==========================================
# DATABASE MODELS
# ==========================================

class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(
        db.String(20), unique=True, nullable=False, index=True
    )
    password = db.Column(db.LargeBinary, nullable=False)
    weight = db.Column(db.Float)
    height = db.Column(db.Float)
    created_at = db.Column(
        db.DateTime,
        server_default=db.func.current_timestamp()
    )


class Exercise(db.Model):
    __tablename__ = "exercises"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    date = db.Column(db.String(10), nullable=False, index=True)
    exercise_type = db.Column(db.String(80), nullable=False)
    intensity = db.Column(db.String(20), nullable=False)
    duration = db.Column(db.Integer, nullable=False)
    calories = db.Column(db.Float, nullable=False, default=0)
    notes = db.Column(db.Text)
    bmi = db.Column(db.Float)
    weight = db.Column(db.Float)
    height = db.Column(db.Float)
    created_at = db.Column(
        db.DateTime,
        server_default=db.func.current_timestamp()
    )


# ==========================================
# DATABASE INITIALIZATION
# ==========================================

def initialize_database():
    with app.app_context():
        db.create_all()


# ==========================================
# HELPER FUNCTIONS
# ==========================================

def current_user():
    uid = session.get("user_id")
    return db.session.get(User, uid) if uid else None


def bmi_value(weight, height):
    if not weight or not height:
        return None

    return round(
        float(weight) / ((float(height) / 100) ** 2), 1
    )


def bmi_category(bmi):
    if bmi is None:
        return "Not available"
    if bmi < 18.5:
        return "Underweight"
    if bmi < 25:
        return "Normal"
    if bmi < 30:
        return "Overweight"
    if bmi < 35:
        return "Obese (Class I)"
    if bmi < 40:
        return "Obese (Class II)"
    return "Obese (Class III)"


def calories_for(kind, intensity, duration, weight):
    rate = CALORIE_TABLE.get(kind, {}).get(intensity, 5)
    return round(
        rate * (float(weight or 70) / 70) * int(duration), 1
    )


def positive_float(value, label, optional=False):
    value = (value or "").strip()

    if not value and optional:
        return None

    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a valid number.")

    if not math.isfinite(number) or number <= 0:
        raise ValueError(f"{label} must be greater than zero.")

    return number


# ==========================================
# HTML TEMPLATE
# ==========================================

BASE = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{ title }} - FitTrack</title>

<style>
:root {
    --bg: #f3f6fb;
    --card: #ffffff;
    --ink: #17243a;
    --muted: #68758a;
    --blue: #2864dc;
    --line: #dce4ef;
    --green: #079b72;
    --red: #d94343;
}

* {
    box-sizing: border-box;
}

body {
    margin: 0;
    background: var(--bg);
    color: var(--ink);
    font-family: Arial, sans-serif;
}

header {
    background: white;
    border-bottom: 1px solid var(--line);
    padding: 16px 5%;
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 12px;
}

.brand {
    font-size: 22px;
    font-weight: bold;
    color: var(--blue);
    text-decoration: none;
}

.nav {
    display: flex;
    gap: 15px;
    flex-wrap: wrap;
}

.nav a {
    color: var(--muted);
    text-decoration: none;
}

main {
    max-width: 1100px;
    margin: 30px auto;
    padding: 0 18px;
}

.card {
    background: white;
    border: 1px solid var(--line);
    border-radius: 15px;
    padding: 22px;
    margin-bottom: 18px;
    box-shadow: 0 5px 22px #1b355408;
}

h1 {
    font-size: 26px;
}

.muted {
    color: var(--muted);
}

.small {
    font-size: 12px;
    color: var(--muted);
}

.grid {
    display: grid;
    grid-template-columns: repeat(
        auto-fit, minmax(190px, 1fr)
    );
    gap: 14px;
}

.metric {
    padding: 18px;
    background: white;
    border: 1px solid var(--line);
    border-radius: 14px;
}

.metric strong {
    display: block;
    font-size: 26px;
    margin: 8px 0;
}

.row {
    display: flex;
    gap: 12px;
    flex-wrap: wrap;
}

.field {
    display: flex;
    flex-direction: column;
    gap: 6px;
    flex: 1;
    min-width: 150px;
    margin: 9px 0;
}

input, select, textarea {
    width: 100%;
    padding: 11px;
    border: 1px solid var(--line);
    border-radius: 9px;
    font: inherit;
}

textarea {
    min-height: 75px;
}

button, .btn {
    display: inline-block;
    border: 0;
    border-radius: 9px;
    padding: 11px 16px;
    background: var(--blue);
    color: white;
    font-weight: bold;
    text-decoration: none;
    cursor: pointer;
}

.secondary {
    background: #e8f0ff !important;
    color: var(--blue) !important;
}

.danger {
    background: #fff0f0 !important;
    color: var(--red) !important;
}

.flash {
    padding: 12px;
    border-radius: 9px;
    background: #e8f0ff;
    color: #194da9;
    margin-bottom: 12px;
}

.activity {
    display: flex;
    gap: 12px;
    align-items: center;
    border-bottom: 1px solid var(--line);
    padding: 13px 0;
    flex-wrap: wrap;
}

.grow {
    flex: 1;
    min-width: 150px;
}

.actions {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    align-items: center;
}

.auth {
    max-width: 430px;
    margin: 8vh auto;
}

.auth h1 {
    color: var(--blue);
}

@media(max-width: 600px) {
    main {
        margin: 18px auto;
    }

    .card {
        padding: 17px;
    }
}
</style>
</head>

<body>

<header>
    <a class="brand" href="{{ url_for('index') }}">
        ✦ FitTrack
    </a>

    <div class="nav">
        {% if user %}
            <span class="muted">Hi, {{ user.username }}</span>
            <a href="{{ url_for('dashboard') }}">Dashboard</a>

            {% if user.username == 'admin' %}
                <a href="{{ url_for('users') }}">Manage users</a>
            {% endif %}

            <a href="{{ url_for('logout') }}">Logout</a>
        {% else %}
            <a href="{{ url_for('login') }}">Login</a>
            <a href="{{ url_for('register') }}">Register</a>
        {% endif %}
    </div>
</header>

<main>
    {% with messages = get_flashed_messages() %}
        {% for message in messages %}
            <div class="flash">{{ message }}</div>
        {% endfor %}
    {% endwith %}

    {{ body|safe }}
</main>

</body>
</html>
"""


def page(title, body, **context):
    template = BASE.replace("{{ body|safe }}", body)

    return render_template_string(
        template,
        title=title,
        user=current_user(),
        **context
    )


# ==========================================
# HOME
# ==========================================

@app.route("/")
def index():
    return redirect(
        url_for("dashboard")
        if current_user()
        else url_for("login")
    )


# ==========================================
# REGISTER
# ==========================================

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        confirm = request.form.get("confirm") or ""

        try:
            if not 4 <= len(username) <= 20:
                raise ValueError("Username must be 4-20 characters.")

            if not username.replace("_", "").isalnum():
                raise ValueError("Invalid username.")

            if len(password) < 6:
                raise ValueError("Password must contain at least 6 characters.")

            if password != confirm:
                raise ValueError("Passwords do not match.")

            weight = positive_float(
                request.form.get("weight"), "Weight", True
            )

            height = positive_float(
                request.form.get("height"), "Height", True
            )

            user = User(
                username=username,
                password=bcrypt.hashpw(
                    password.encode(), bcrypt.gensalt()
                ),
                weight=weight,
                height=height
            )

            db.session.add(user)
            db.session.commit()

            flash("Account created successfully.")
            return redirect(url_for("login"))

        except ValueError as e:
            db.session.rollback()
            flash(str(e))

        except IntegrityError:
            db.session.rollback()
            flash("Username already exists.")

    body = """
    <div class="auth">
    <section class="card">
        <h1>Create account</h1>
        <p class="muted">Start tracking your fitness progress.</p>

        <form method="post">
            <label class="field">
                Username
                <input name="username" minlength="4" maxlength="20" required>
            </label>

            <label class="field">
                Password
                <input name="password" type="password" minlength="6" required>
            </label>

            <label class="field">
                Confirm password
                <input name="confirm" type="password" required>
            </label>

            <div class="row">
                <label class="field">
                    Weight (kg)
                    <input name="weight" type="number" step="0.1" min="0.1">
                </label>

                <label class="field">
                    Height (cm)
                    <input name="height" type="number" step="0.1" min="0.1">
                </label>
            </div>

            <button>Create account</button>
        </form>

        <p>Already registered?
            <a href="{{ url_for('login') }}">Sign in</a>
        </p>
    </section>
    </div>
    """

    return page("Register", body)


# ==========================================
# LOGIN
# ==========================================

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""

        user = User.query.filter_by(
            username=username
        ).first()

        try:
            valid = (
                user is not None
                and bcrypt.checkpw(
                    password.encode(),
                    bytes(user.password)
                )
            )
        except (ValueError, TypeError):
            valid = False

        if valid:
            session.clear()
            session["user_id"] = user.id

            return redirect(url_for("dashboard"))

        flash("Incorrect username or password.")

    body = """
    <div class="auth">
    <section class="card">
        <h1>Welcome back</h1>
        <p class="muted">Sign in to continue your fitness journey.</p>

        <form method="post">
            <label class="field">
                Username
                <input name="username" required>
            </label>

            <label class="field">
                Password
                <input name="password" type="password" required>
            </label>

            <button>Sign in</button>
        </form>

        <p>New here?
            <a href="{{ url_for('register') }}">Create an account</a>
        </p>
    </section>
    </div>
    """

    return page("Login", body)


# ==========================================
# LOGOUT
# ==========================================

@app.route("/logout")
def logout():

    session.clear()

    return redirect(url_for("login"))


# ==========================================
# DASHBOARD
# ==========================================

@app.route("/dashboard", methods=["GET", "POST"])
def dashboard():

    user = current_user()

    if not user:
        return redirect(url_for("login"))

    if request.method == "POST":

        action = request.form.get("action")

        try:

            if action == "profile":

                user.weight = positive_float(
                    request.form.get("weight"), "Weight", True
                )

                user.height = positive_float(
                    request.form.get("height"), "Height", True
                )

                db.session.commit()
                flash("Profile updated.")

            elif action in ("save", "update"):

                kind = request.form.get("exercise_type")
                intensity = request.form.get("intensity") or "Moderate"

                duration = int(
                    request.form.get("duration") or 0
                )

                if kind not in CALORIE_TABLE:
                    raise ValueError("Select a valid exercise.")

                if intensity not in INTENSITIES:
                    raise ValueError("Select a valid intensity.")

                if not 1 <= duration <= 1440:
                    raise ValueError("Duration must be 1-1440 minutes.")

                weight = positive_float(
                    request.form.get("workout_weight"),
                    "Weight",
                    True
                )

                height = positive_float(
                    request.form.get("workout_height"),
                    "Height",
                    True
                )

                weight = weight if weight is not None else user.weight
                height = height if height is not None else user.height

                bmi = bmi_value(weight, height)

                calories = calories_for(
                    kind, intensity, duration, weight
                )

                notes = (
                    request.form.get("notes") or ""
                ).strip()

                edit_id = request.form.get("exercise_id")

                if action == "update" and edit_id:

                    record = Exercise.query.filter_by(
                        id=int(edit_id),
                        user_id=user.id
                    ).first()

                    if not record:
                        raise ValueError("Workout not found.")

                else:

                    record = Exercise(user_id=user.id)
                    db.session.add(record)

                record.date = date.today().isoformat()
                record.exercise_type = kind
                record.intensity = intensity
                record.duration = duration
                record.calories = calories
                record.notes = notes
                record.bmi = bmi
                record.weight = weight
                record.height = height

                db.session.commit()
                flash("Workout saved.")

            return redirect(url_for("dashboard"))

        except (ValueError, TypeError) as e:
            db.session.rollback()
            flash(str(e))

    rows = Exercise.query.filter_by(
        user_id=user.id
    ).order_by(
        Exercise.date.desc(),
        Exercise.id.desc()
    ).all()

    total_minutes = sum(r.duration or 0 for r in rows)
    total_calories = sum(r.calories or 0 for r in rows)

    latest_bmi = next(
        (r.bmi for r in rows if r.bmi is not None),
        bmi_value(user.weight, user.height)
    )

    days = sorted(
        {
            date.fromisoformat(r.date)
            for r in rows if r.date
        },
        reverse=True
    )

    streak = 0

    if days and days[0] in (
        date.today(),
        date.today() - timedelta(days=1)
    ):

        streak = 1

        for a, b in zip(days, days[1:]):

            if (a - b).days == 1:
                streak += 1
            else:
                break

    edit = request.args.get("edit")

    editing = None

    if edit and edit.isdigit():

        editing = Exercise.query.filter_by(
            id=int(edit),
            user_id=user.id
        ).first()

    body = """
    <section style="margin-bottom:20px">
        <h1>Fitness Dashboard</h1>
        <p class="muted">
            Build healthy habits, one workout at a time.
        </p>
    </section>

    <section class="grid">

        <div class="metric">
            <span class="small">TOTAL WORKOUT TIME</span>
            <strong>{{ total_minutes }} min</strong>
            <span class="small">Across all workouts</span>
        </div>

        <div class="metric">
            <span class="small">CALORIES BURNED</span>
            <strong>{{ "%.0f"|format(total_calories) }} kcal</strong>
            <span class="small">Estimated total</span>
        </div>

        <div class="metric">
            <span class="small">LATEST BMI</span>
            <strong>
                {{ "%.1f"|format(latest_bmi) if latest_bmi is not none else "—" }}
            </strong>
            <span class="small">{{ bmi_category(latest_bmi) }}</span>
        </div>

        <div class="metric">
            <span class="small">CURRENT STREAK</span>
            <strong>{{ streak }} days</strong>
            <span class="small">Consecutive workout days</span>
        </div>

    </section>

    <section class="card" style="margin-top:18px">

        <h2>Your Profile</h2>

        <form method="post">

            <input type="hidden" name="action" value="profile">

            <div class="row">

                <label class="field">
                    Weight (kg)
                    <input
                        name="weight"
                        type="number"
                        step="0.1"
                        min="0.1"
                        value="{{ user.weight or '' }}"
                    >
                </label>

                <label class="field">
                    Height (cm)
                    <input
                        name="height"
                        type="number"
                        step="0.1"
                        min="0.1"
                        value="{{ user.height or '' }}"
                    >
                </label>

            </div>

            <button class="secondary">Save profile</button>

        </form>

    </section>

    <section class="card">

        <h2>{{ "Edit workout" if editing else "Log a workout" }}</h2>

        <form method="post">

            <input
                type="hidden"
                name="action"
                value="{{ 'update' if editing else 'save' }}"
            >

            <input
                type="hidden"
                name="exercise_id"
                value="{{ editing.id if editing else '' }}"
            >

            <div class="row">

                <label class="field">
                    Exercise type

                    <select name="exercise_type" required>

                        <option value="">Select activity</option>

                        {% for k in exercise_types %}

                        <option value="{{ k }}"
                        {{ "selected" if editing and editing.exercise_type == k else "" }}>
                            {{ k }}
                        </option>

                        {% endfor %}

                    </select>
                </label>

                <label class="field">
                    Intensity

                    <select name="intensity">

                        {% for x in intensities %}

                        <option value="{{ x }}"
                        {{ "selected" if editing and editing.intensity == x or not editing and x == "Moderate" else "" }}>
                            {{ x }}
                        </option>

                        {% endfor %}

                    </select>
                </label>

                <label class="field">
                    Duration (minutes)

                    <input
                        name="duration"
                        type="number"
                        min="1"
                        max="1440"
                        value="{{ editing.duration if editing else '' }}"
                        required
                    >
                </label>

            </div>

            <div class="row">

                <label class="field">
                    Weight (kg)

                    <input
                        name="workout_weight"
                        type="number"
                        step="0.1"
                        min="0.1"
                        placeholder="Use profile if blank"
                        value="{{ editing.weight if editing and editing.weight else '' }}"
                    >
                </label>

                <label class="field">
                    Height (cm)

                    <input
                        name="workout_height"
                        type="number"
                        step="0.1"
                        min="0.1"
                        placeholder="Use profile if blank"
                        value="{{ editing.height if editing and editing.height else '' }}"
                    >
                </label>

            </div>

            <label class="field">
                Notes (optional)

                <textarea name="notes">{{ editing.notes if editing else '' }}</textarea>
            </label>

            <div class="actions">

                <button>
                    {{ "Update workout" if editing else "Add workout" }}
                </button>

                {% if editing %}

                <a class="btn secondary" href="{{ url_for('dashboard') }}">
                    Cancel edit
                </a>

                {% endif %}

            </div>

        </form>

    </section>

    <section class="card">

        <h2>Recent Activity</h2>
        <p class="muted">Your latest 30 saved workouts.</p>

        {% for r in rows[:30] %}

        <div class="activity">

            <div class="grow">

                <strong>
                    {{ r.exercise_type }} · {{ r.date }}
                </strong>

                <div class="small">
                    {{ r.intensity }} ·
                    {{ r.duration }} min ·
                    {{ "%.0f"|format(r.calories or 0) }} kcal

                    {% if r.notes %}
                    · {{ r.notes }}
                    {% endif %}
                </div>

            </div>

            <div class="actions">

                <a
                    class="btn secondary"
                    href="{{ url_for('dashboard', edit=r.id) }}"
                >
                    Edit
                </a>

                <form
                    method="post"
                    action="{{ url_for('delete_exercise', exercise_id=r.id) }}"
                    onsubmit="return confirm('Delete this workout?')"
                >

                    <button class="danger">Delete</button>

                </form>

            </div>

        </div>

        {% else %}

        <p class="muted">
            No workouts yet. Add your first workout above.
        </p>

        {% endfor %}

    </section>

    <p class="small">
        BMI and calorie values are estimates and are not medical diagnoses.
    </p>
    """

    return page(
        "Dashboard",
        body,
        total_minutes=total_minutes,
        total_calories=total_calories,
        latest_bmi=latest_bmi,
        bmi_category=bmi_category,
        streak=streak,
        rows=rows,
        editing=editing,
        exercise_types=list(CALORIE_TABLE),
        intensities=INTENSITIES
    )


# ==========================================
# DELETE WORKOUT
# ==========================================

@app.post("/workouts/<int:exercise_id>/delete")
def delete_exercise(exercise_id):

    user = current_user()

    if not user:
        return redirect(url_for("login"))

    record = Exercise.query.filter_by(
        id=exercise_id,
        user_id=user.id
    ).first()

    if record:

        db.session.delete(record)
        db.session.commit()

        flash("Workout deleted.")

    return redirect(url_for("dashboard"))


# ==========================================
# ADMIN USER MANAGEMENT
# ==========================================

@app.route("/users")
def users():

    user = current_user()

    if not user:
        return redirect(url_for("login"))

    if user.username != "admin":

        flash("Admin access only.")
        return redirect(url_for("dashboard"))

    people = User.query.order_by(User.id).all()

    body = """
    <section class="card">

        <h1>Manage Users</h1>

        <p class="muted">Admin account management.</p>

        {% for person in people %}

        <div class="activity">

            <div class="grow">

                <strong>{{ person.username }}</strong>

                <div class="small">
                    Weight: {{ person.weight or "—" }} kg ·
                    Height: {{ person.height or "—" }} cm
                </div>

            </div>

            {% if person.id != user.id %}

            <form
                method="post"
                action="{{ url_for('delete_user', user_id=person.id) }}"
                onsubmit="return confirm('Delete this account and all workout history?')"
            >

                <button class="danger">Delete user</button>

            </form>

            {% endif %}

        </div>

        {% else %}

        <p>No users found.</p>

        {% endfor %}

    </section>
    """

    return page("Manage Users", body, people=people)


@app.post("/users/<int:user_id>/delete")
def delete_user(user_id):

    admin = current_user()

    if not admin:
        return redirect(url_for("login"))

    if admin.username != "admin":

        flash("Admin access only.")
        return redirect(url_for("dashboard"))

    if user_id != admin.id:

        Exercise.query.filter_by(
            user_id=user_id
        ).delete()

        person = db.session.get(User, user_id)

        if person:
            db.session.delete(person)

        db.session.commit()

        flash("User and workout history deleted.")

    return redirect(url_for("users"))


# ==========================================
# HEALTH CHECK
# ==========================================

@app.get("/health")
def health():

    try:

        db.session.execute(text("SELECT 1"))

        return {
            "status": "ok",
            "database": "connected"
        }

    except Exception:

        db.session.rollback()

        return {
            "status": "error",
            "database": "unavailable"
        }, 503


# ==========================================
# ERROR HANDLER
# ==========================================

@app.errorhandler(500)
def server_error(error):

    db.session.rollback()

    return page(
        "Server Error",
        """
        <section class="card">
            <h1>Something went wrong</h1>
            <p>Please try again.</p>
            <p>Check Vercel function logs if the issue continues.</p>
        </section>
        """
    ), 500


# ==========================================
# LOCAL DEVELOPMENT
# ==========================================

if __name__ == "__main__":
    initialize_database()

    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=False
    )
else:
    initialize_database()