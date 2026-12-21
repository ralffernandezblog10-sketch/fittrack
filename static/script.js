
/* ==========================================
   FITTRACK FITNESS TRACKER
   Frontend JavaScript
   Flask API + JWT Authentication
========================================== */

// API configuration
const API_BASE_URL = "";

// Local storage keys
const TOKEN_KEY = "fittrack_token";
const USER_KEY = "fittrack_user";

// ==========================================
// API HELPER
// ==========================================

function getToken() {
    return localStorage.getItem(TOKEN_KEY);
}

function getHeaders(includeAuth = true) {
    const headers = {
        "Content-Type": "application/json"
    };

    if (includeAuth && getToken()) {
        headers.Authorization = `Bearer ${getToken()}`;
    }

    return headers;
}

async function apiRequest(endpoint, options = {}) {
    const response = await fetch(`${API_BASE_URL}${endpoint}`, {
        ...options,
        headers: {
            ...getHeaders(options.auth !== false),
            ...(options.headers || {})
        }
    });

    let data = {};

    try {
        data = await response.json();
    } catch {
        data = {};
    }

    if (response.status === 401 && endpoint !== "/login") {
        logout(false);
        throw new Error("Session expired. Please log in again.");
    }

    if (!response.ok) {
        throw new Error(
            data.message || data.error || `Request failed (${response.status})`
        );
    }

    return data;
}

// ==========================================
// NOTIFICATIONS
// ==========================================

function showMessage(message, type = "success", target = "message") {
    let element = document.getElementById(target);

    if (!element) {
        element = document.createElement("div");
        element.id = target;
        element.className = "alert";
        document.body.prepend(element);
    }

    element.textContent = message;
    element.className = `alert alert-${type}`;
    element.style.display = "block";

    setTimeout(() => {
        element.style.display = "none";
    }, 4000);
}

// ==========================================
// AUTHENTICATION
// ==========================================

// REGISTER
async function registerUser(event) {
    event.preventDefault();

    const username = document.getElementById("username")?.value.trim();
    const email = document.getElementById("email")?.value.trim();
    const password = document.getElementById("password")?.value;

    if (!username || !email || !password) {
        showMessage("Please complete all fields.", "danger");
        return;
    }

    try {
        const result = await apiRequest("/register", {
            method: "POST",
            auth: false,
            body: JSON.stringify({
                username,
                email,
                password
            })
        });

        showMessage(
            result.message || "Registration successful!",
            "success"
        );

        setTimeout(() => {
            window.location.href = "login.html";
        }, 1200);

    } catch (error) {
        showMessage(error.message, "danger");
    }
}

// LOGIN
async function loginUser(event) {
    event.preventDefault();

    const username = document.getElementById("username")?.value.trim();
    const password = document.getElementById("password")?.value;

    if (!username || !password) {
        showMessage("Enter your username and password.", "danger");
        return;
    }

    try {
        const result = await apiRequest("/login", {
            method: "POST",
            auth: false,
            body: JSON.stringify({
                username,
                password
            })
        });

        if (!result.token) {
            throw new Error("Login response did not contain a token.");
        }

        localStorage.setItem(TOKEN_KEY, result.token);

        if (result.user) {
            localStorage.setItem(USER_KEY, JSON.stringify(result.user));
        }

        showMessage("Login successful!", "success");

        setTimeout(() => {
            window.location.href = "index.html";
        }, 700);

    } catch (error) {
        showMessage(error.message, "danger");
    }
}

// LOGOUT
function logout(showAlert = true) {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);

    if (showAlert) {
        alert("You have been logged out.");
    }

    window.location.href = "login.html";
}

// CHECK LOGIN
function requireLogin() {
    if (!getToken()) {
        window.location.href = "login.html";
        return false;
    }

    return true;
}

// ==========================================
// CURRENT USER
// ==========================================

async function loadCurrentUser() {
    if (!getToken()) return;

    try {
        const result = await apiRequest("/me");

        const user = result.user || result.data || result;

        localStorage.setItem(USER_KEY, JSON.stringify(user));

        const usernameElements = document.querySelectorAll(
            "#displayUsername, .display-username"
        );

        usernameElements.forEach(element => {
            element.textContent = user.username || "User";
        });

        const emailElements = document.querySelectorAll(
            "#displayEmail, .display-email"
        );

        emailElements.forEach(element => {
            element.textContent = user.email || "";
        });

    } catch (error) {
        console.error("User loading error:", error.message);
    }
}

// ==========================================
// WORKOUT MANAGEMENT
// ==========================================

async function loadWorkouts() {
    if (!getToken()) return;

    try {
        const result = await apiRequest("/workouts");

        const workouts = result.workouts || result.data || [];

        displayWorkouts(workouts);
        updateWorkoutStatistics(workouts);

    } catch (error) {
        console.error("Workout loading error:", error.message);
        showMessage(error.message, "danger");
    }
}

// DISPLAY WORKOUTS
function displayWorkouts(workouts) {
    const tableBody = document.getElementById("workoutsTableBody");

    if (!tableBody) return;

    tableBody.innerHTML = "";

    if (!workouts.length) {
        tableBody.innerHTML = `
            <tr>
                <td colspan="6" class="text-center">
                    No workouts recorded yet.
                </td>
            </tr>
        `;
        return;
    }

    workouts.forEach(workout => {
        const row = document.createElement("tr");

        const values = [
            workout.exercise,
            workout.duration,
            workout.calories,
            workout.date
        ];

        values.forEach(value => {
            const cell = document.createElement("td");
            cell.textContent = value ?? "";
            row.appendChild(cell);
        });

        const actions = document.createElement("td");

        const editButton = document.createElement("button");
        editButton.className = "btn btn-primary btn-sm";
        editButton.textContent = "Edit";
        editButton.addEventListener("click", () => {
            editWorkout(workout);
        });

        const deleteButton = document.createElement("button");
        deleteButton.className = "btn btn-danger btn-sm";
        deleteButton.textContent = "Delete";
        deleteButton.style.marginLeft = "5px";
        deleteButton.addEventListener("click", () => {
            deleteWorkout(workout.id);
        });

        actions.append(editButton, deleteButton);
        row.appendChild(actions);

        tableBody.appendChild(row);
    });
}

// ADD WORKOUT
async function addWorkout(event) {
    event.preventDefault();

    const exercise = document.getElementById("exercise")?.value.trim();
    const duration = Number(
        document.getElementById("duration")?.value
    );
    const calories = Number(
        document.getElementById("calories")?.value
    );
    const date = document.getElementById("workoutDate")?.value;

    if (!exercise || !duration || !calories || !date) {
        showMessage("Please complete all workout fields.", "danger");
        return;
    }

    if (duration <= 0 || calories < 0) {
        showMessage("Enter valid workout values.", "danger");
        return;
    }

    try {
        const result = await apiRequest("/workouts", {
            method: "POST",
            body: JSON.stringify({
                exercise,
                duration,
                calories,
                date
            })
        });

        showMessage(
            result.message || "Workout added successfully!",
            "success"
        );

        document.getElementById("workoutForm")?.reset();

        await loadWorkouts();

    } catch (error) {
        showMessage(error.message, "danger");
    }
}

// EDIT WORKOUT
async function editWorkout(workout) {
    const exercise = prompt(
        "Exercise name:",
        workout.exercise || ""
    );

    if (exercise === null) return;

    const duration = prompt(
        "Duration in minutes:",
        workout.duration || ""
    );

    if (duration === null) return;

    const calories = prompt(
        "Calories burned:",
        workout.calories || ""
    );

    if (calories === null) return;

    const date = prompt(
        "Workout date (YYYY-MM-DD):",
        workout.date || ""
    );

    if (date === null) return;

    if (
        !exercise.trim() ||
        !Number.isFinite(Number(duration)) ||
        Number(duration) <= 0 ||
        !Number.isFinite(Number(calories)) ||
        Number(calories) < 0 ||
        !date
    ) {
        showMessage("Please enter valid workout information.", "danger");
        return;
    }

    try {
        const result = await apiRequest(`/workouts/${workout.id}`, {
            method: "PUT",
            body: JSON.stringify({
                exercise: exercise.trim(),
                duration: Number(duration),
                calories: Number(calories),
                date
            })
        });

        showMessage(
            result.message || "Workout updated successfully!",
            "success"
        );

        await loadWorkouts();

    } catch (error) {
        showMessage(error.message, "danger");
    }
}

// DELETE WORKOUT
async function deleteWorkout(id) {
    if (!confirm("Are you sure you want to delete this workout?")) {
        return;
    }

    try {
        const result = await apiRequest(`/workouts/${id}`, {
            method: "DELETE"
        });

        showMessage(
            result.message || "Workout deleted successfully!",
            "success"
        );

        await loadWorkouts();

    } catch (error) {
        showMessage(error.message, "danger");
    }
}

// UPDATE DASHBOARD STATISTICS
function updateWorkoutStatistics(workouts) {
    const totalWorkouts = workouts.length;

    const totalCalories = workouts.reduce(
        (sum, workout) => sum + Number(workout.calories || 0),
        0
    );

    const totalMinutes = workouts.reduce(
        (sum, workout) => sum + Number(workout.duration || 0),
        0
    );

    setText("totalWorkouts", totalWorkouts);
    setText("totalCalories", totalCalories);
    setText("totalMinutes", totalMinutes);
}

function setText(id, value) {
    const element = document.getElementById(id);

    if (element) {
        element.textContent = value;
    }
}

// ==========================================
// BMI CALCULATOR
// ==========================================

async function calculateBMI(event) {
    event.preventDefault();

    const weight = Number(
        document.getElementById("weight")?.value
    );

    const height = Number(
        document.getElementById("height")?.value
    );

    if (
        !Number.isFinite(weight) ||
        !Number.isFinite(height) ||
        weight <= 0 ||
        height <= 0
    ) {
        showMessage("Enter valid weight and height.", "danger");
        return;
    }

    try {
        const result = await apiRequest("/bmi", {
            method: "POST",
            body: JSON.stringify({
                weight,
                height
            })
        });

        const bmi = result.bmi ?? result.data?.bmi;

        if (bmi === undefined) {
            throw new Error("BMI result was not returned by the API.");
        }

        setText("bmiResult", Number(bmi).toFixed(2));

        const category =
            result.category ||
            result.data?.category ||
            getBMICategory(Number(bmi));

        setText("bmiCategory", category);

        const resultBox = document.getElementById("bmiResultBox");

        if (resultBox) {
            resultBox.style.display = "block";
        }

    } catch (error) {
        showMessage(error.message, "danger");
    }
}

function getBMICategory(bmi) {
    if (bmi < 18.5) return "Underweight";
    if (bmi < 25) return "Normal weight";
    if (bmi < 30) return "Overweight";
    return "Obesity";
}

// ==========================================
// CALORIE CALCULATOR
// ==========================================

async function calculateCalories(event) {
    event.preventDefault();

    const age = Number(document.getElementById("age")?.value);
    const weight = Number(document.getElementById("calWeight")?.value);
    const height = Number(document.getElementById("calHeight")?.value);

    const gender = document.getElementById("gender")?.value;
    const activity = document.getElementById("activityLevel")?.value;

    if (
        !Number.isFinite(age) ||
        !Number.isFinite(weight) ||
        !Number.isFinite(height) ||
        age <= 0 ||
        weight <= 0 ||
        height <= 0 ||
        !gender ||
        !activity
    ) {
        showMessage("Please complete all calorie calculator fields.", "danger");
        return;
    }

    try {
        const result = await apiRequest("/calories", {
            method: "POST",
            body: JSON.stringify({
                age,
                weight,
                height,
                gender,
                activity_level: activity
            })
        });

        const calories =
            result.calories ??
            result.daily_calories ??
            result.data?.calories ??
            result.data?.daily_calories;

        if (calories === undefined) {
            throw new Error("Calorie result was not returned by the API.");
        }

        setText("calorieResult", calories);

        const resultBox = document.getElementById("calorieResultBox");

        if (resultBox) {
            resultBox.style.display = "block";
        }

    } catch (error) {
        showMessage(error.message, "danger");
    }
}

// ==========================================
// DATE HELPER
// ==========================================

function setTodayDate() {
    const dateInput = document.getElementById("workoutDate");

    if (dateInput && !dateInput.value) {
        const today = new Date();
        const localDate = new Date(
            today.getTime() - today.getTimezoneOffset() * 60000
        ).toISOString().split("T")[0];

        dateInput.value = localDate;
    }
}

// ==========================================
// FORM EVENT LISTENERS
// ==========================================

document.addEventListener("DOMContentLoaded", () => {

    // Login page
    document.getElementById("loginForm")
        ?.addEventListener("submit", loginUser);

    // Register page
    document.getElementById("registerForm")
        ?.addEventListener("submit", registerUser);

    // Workout form
    document.getElementById("workoutForm")
        ?.addEventListener("submit", addWorkout);

    // BMI form
    document.getElementById("bmiForm")
        ?.addEventListener("submit", calculateBMI);

    // Calorie form
    document.getElementById("calorieForm")
        ?.addEventListener("submit", calculateCalories);

    // Logout buttons
    document.querySelectorAll("#logoutBtn, .logout-btn")
        .forEach(button => {
            button.addEventListener("click", () => logout());
        });

    // Dashboard initialization
    const isLoginPage = window.location.pathname.endsWith("login.html");
    const isRegisterPage = window.location.pathname.endsWith("register.html");

    if (!isLoginPage && !isRegisterPage && getToken()) {
        loadCurrentUser();
        loadWorkouts();
        setTodayDate();
    }
});
