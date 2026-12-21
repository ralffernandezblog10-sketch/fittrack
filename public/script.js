
/* =====================================================
   FITTRACK - MAIN JAVASCRIPT
   Flask + TiDB Cloud + Vercel
===================================================== */

// =====================================================
// API CONFIGURATION
// =====================================================

const API_BASE = window.location.origin;

const API = {
    register: "/register",
    login: "/login",
    me: "/api/me",
    workouts: "/api/workouts",
    bmi: "/api/bmi",
    calories: "/api/calories"
};


// =====================================================
// AUTHENTICATION
// =====================================================

function getToken() {
    return localStorage.getItem("fittrack_token");
}

function getUser() {
    try {
        return JSON.parse(
            localStorage.getItem("fittrack_user")
        );
    } catch {
        return null;
    }
}

function saveSession(token, user) {
    localStorage.setItem("fittrack_token", token);
    localStorage.setItem(
        "fittrack_user",
        JSON.stringify(user)
    );
}

function clearSession() {
    localStorage.removeItem("fittrack_token");
    localStorage.removeItem("fittrack_user");
}

function requireAuth() {
    if (!getToken()) {
        window.location.replace("/login");
        return false;
    }

    return true;
}


// =====================================================
// API REQUEST
// =====================================================

async function apiRequest(endpoint, options = {}) {

    const headers = {
        ...(options.headers || {})
    };

    if (!(options.body instanceof FormData)) {
        headers["Content-Type"] = "application/json";
    }

    const token = getToken();

    if (token) {
        headers.Authorization = `Bearer ${token}`;
    }

    try {

        const response = await fetch(
            `${API_BASE}${endpoint}`,
            {
                ...options,
                headers
            }
        );

        const contentType = response.headers.get(
            "content-type"
        ) || "";

        let result = {};

        if (contentType.includes("application/json")) {
            result = await response.json();
        } else {
            const message = await response.text();
            result.message = message || "Invalid server response.";
        }

        if (response.status === 401 && token) {

            clearSession();

            if (
                !["/login", "/register"].includes(
                    window.location.pathname
                )
            ) {
                window.location.replace("/login");
            }

            throw new Error(
                result.message || "Session expired. Please login again."
            );
        }

        if (!response.ok) {
            throw new Error(
                result.message || "Request failed."
            );
        }

        return result;

    } catch (error) {

        console.error("API Error:", error);

        throw error;
    }
}


// =====================================================
// NOTIFICATION
// =====================================================

function showToast(message, type = "success") {

    let toast = document.getElementById("toast");

    if (!toast) {

        toast = document.createElement("div");

        toast.id = "toast";
        toast.className = "toast";

        document.body.appendChild(toast);
    }

    toast.textContent = message;
    toast.className = `toast ${type}`;
    toast.style.display = "block";

    if (window.toastTimer) {
        clearTimeout(window.toastTimer);
    }

    window.toastTimer = setTimeout(() => {
        toast.style.display = "none";
    }, 3000);
}


// =====================================================
// REGISTER
// =====================================================

async function registerUser(event) {

    event.preventDefault();

    const username = document.getElementById("username")?.value.trim();
    const email = document.getElementById("email")?.value.trim();
    const password = document.getElementById("password")?.value;

    if (!username || !email || !password) {
        showToast("Please complete all fields.", "error");
        return;
    }

    if (password.length < 8) {
        showToast(
            "Password must contain at least 8 characters.",
            "error"
        );
        return;
    }

    try {

        const result = await apiRequest(API.register, {
            method: "POST",
            body: JSON.stringify({
                username,
                email,
                password
            })
        });

        showToast(result.message);

        event.target.reset();

        setTimeout(() => {
            window.location.href = "/login";
        }, 1000);

    } catch (error) {
        showToast(error.message, "error");
    }
}


// =====================================================
// LOGIN
// =====================================================

async function loginUser(event) {

    event.preventDefault();

    const username = document.getElementById("username")?.value.trim();
    const password = document.getElementById("password")?.value;

    if (!username || !password) {
        showToast(
            "Username and password are required.",
            "error"
        );
        return;
    }

    try {

        const result = await apiRequest(API.login, {
            method: "POST",
            body: JSON.stringify({
                username,
                password
            })
        });

        if (!result.data?.token || !result.data?.user) {
            throw new Error("Invalid login response.");
        }

        saveSession(
            result.data.token,
            result.data.user
        );

        showToast("Login successful!");

        setTimeout(() => {
            window.location.href = "/dashboard";
        }, 500);

    } catch (error) {
        showToast(error.message, "error");
    }
}


// =====================================================
// LOGOUT
// =====================================================

function logout() {

    clearSession();

    window.location.replace("/login");
}


// =====================================================
// USER INFORMATION
// =====================================================

function displayUser() {

    const user = getUser();

    if (!user) return;

    document.querySelectorAll(
        ".username-display"
    ).forEach(element => {
        element.textContent = user.username;
    });

    const avatar = document.getElementById("userAvatar");

    if (avatar) {
        avatar.textContent = user.username
            .charAt(0)
            .toUpperCase();
    }
}


// =====================================================
// CURRENT USER FROM DATABASE
// =====================================================

async function loadCurrentUser() {

    if (!requireAuth()) return;

    try {

        const result = await apiRequest(API.me);

        if (result.data) {

            localStorage.setItem(
                "fittrack_user",
                JSON.stringify(result.data)
            );

            displayUser();
        }

    } catch (error) {
        showToast(error.message, "error");
    }
}


// =====================================================
// DASHBOARD
// =====================================================

async function loadDashboard() {

    if (!requireAuth()) return;

    displayUser();

    try {

        const result = await apiRequest(API.workouts);

        const workouts = Array.isArray(result.data)
            ? result.data
            : [];

        const totalWorkouts = workouts.length;

        const totalCalories = workouts.reduce(
            (sum, workout) =>
                sum + Number(workout.calories || 0),
            0
        );

        const totalMinutes = workouts.reduce(
            (sum, workout) =>
                sum + Number(workout.duration || 0),
            0
        );

        const today = getLocalDate();

        const todayWorkouts = workouts.filter(
            workout => workout.date === today
        ).length;

        setText("totalWorkouts", totalWorkouts);
        setText("totalCalories", Math.round(totalCalories));
        setText("totalMinutes", totalMinutes);
        setText("todayWorkouts", todayWorkouts);

        displayRecentWorkouts(
            workouts.slice(0, 5)
        );

    } catch (error) {
        showToast(error.message, "error");
    }
}


// =====================================================
// SET TEXT
// =====================================================

function setText(id, value) {

    const element = document.getElementById(id);

    if (element) {
        element.textContent = value;
    }
}


// =====================================================
// LOCAL DATE
// =====================================================

function getLocalDate() {

    const now = new Date();

    const year = now.getFullYear();

    const month = String(
        now.getMonth() + 1
    ).padStart(2, "0");

    const day = String(
        now.getDate()
    ).padStart(2, "0");

    return `${year}-${month}-${day}`;
}


// =====================================================
// RECENT WORKOUTS
// =====================================================

function displayRecentWorkouts(workouts) {

    const container = document.getElementById(
        "recentWorkouts"
    );

    if (!container) return;

    if (!workouts.length) {

        container.innerHTML = `
            <tr>
                <td colspan="4" class="empty-state">
                    No workouts yet. Add your first workout!
                </td>
            </tr>
        `;

        return;
    }

    container.innerHTML = workouts.map(workout => `

        <tr>
            <td>${escapeHTML(workout.exercise)}</td>
            <td>${Number(workout.duration)} min</td>
            <td>${Number(workout.calories).toFixed(1)}</td>
            <td>${escapeHTML(workout.date)}</td>
        </tr>

    `).join("");
}


// =====================================================
// GET WORKOUTS
// =====================================================

async function loadWorkouts() {

    if (!requireAuth()) return;

    try {

        const result = await apiRequest(API.workouts);

        displayWorkouts(
            Array.isArray(result.data)
                ? result.data
                : []
        );

    } catch (error) {
        showToast(error.message, "error");
    }
}


// =====================================================
// DISPLAY WORKOUTS
// =====================================================

function displayWorkouts(workouts) {

    const container = document.getElementById(
        "workoutList"
    );

    if (!container) return;

    if (!workouts.length) {

        container.innerHTML = `
            <tr>
                <td colspan="5" class="empty-state">
                    No workout records found.
                </td>
            </tr>
        `;

        return;
    }

    container.innerHTML = workouts.map(workout => `

        <tr>
            <td>${escapeHTML(workout.exercise)}</td>

            <td>${Number(workout.duration)} min</td>

            <td>${Number(workout.calories).toFixed(1)}</td>

            <td>${escapeHTML(workout.date)}</td>

            <td>
                <div class="table-actions">

                    <button
                        type="button"
                        class="btn btn-secondary"
                        onclick="editWorkout(${Number(workout.id)})">
                        Edit
                    </button>

                    <button
                        type="button"
                        class="btn btn-danger"
                        onclick="deleteWorkout(${Number(workout.id)})">
                        Delete
                    </button>

                </div>
            </td>
        </tr>

    `).join("");
}


// =====================================================
// ADD WORKOUT
// =====================================================

async function addWorkout(event) {

    event.preventDefault();

    const exercise = document.getElementById(
        "exercise"
    )?.value.trim();

    const duration = Number(
        document.getElementById("duration")?.value
    );

    const calories = Number(
        document.getElementById("calories")?.value
    );

    const workoutDate = document.getElementById(
        "workoutDate"
    )?.value;

    if (!exercise) {
        showToast("Exercise name is required.", "error");
        return;
    }

    if (
        !Number.isInteger(duration) ||
        duration <= 0 ||
        duration > 1440
    ) {
        showToast("Invalid workout duration.", "error");
        return;
    }

    if (!Number.isFinite(calories) || calories < 0) {
        showToast("Invalid calories.", "error");
        return;
    }

    try {

        const result = await apiRequest(
            API.workouts,
            {
                method: "POST",
                body: JSON.stringify({
                    exercise,
                    duration,
                    calories,
                    date: workoutDate || getLocalDate()
                })
            }
        );

        showToast(result.message);

        event.target.reset();

        await loadWorkouts();

    } catch (error) {
        showToast(error.message, "error");
    }
}


// =====================================================
// EDIT WORKOUT
// =====================================================

async function editWorkout(id) {

    try {

        const result = await apiRequest(
            `${API.workouts}/${id}`
        );

        const workout = result.data;

        if (!workout) {
            throw new Error("Workout not found.");
        }

        const exercise = prompt(
            "Exercise name:",
            workout.exercise
        );

        if (exercise === null) return;

        const duration = prompt(
            "Duration in minutes:",
            workout.duration
        );

        if (duration === null) return;

        const calories = prompt(
            "Calories burned:",
            workout.calories
        );

        if (calories === null) return;

        const workoutDate = prompt(
            "Date (YYYY-MM-DD):",
            workout.date
        );

        if (workoutDate === null) return;

        const resultUpdate = await apiRequest(
            `${API.workouts}/${id}`,
            {
                method: "PUT",
                body: JSON.stringify({
                    exercise,
                    duration,
                    calories,
                    date: workoutDate
                })
            }
        );

        showToast(resultUpdate.message);

        await loadWorkouts();

    } catch (error) {
        showToast(error.message, "error");
    }
}


// =====================================================
// DELETE WORKOUT
// =====================================================

async function deleteWorkout(id) {

    const confirmed = confirm(
        "Are you sure you want to delete this workout?"
    );

    if (!confirmed) return;

    try {

        const result = await apiRequest(
            `${API.workouts}/${id}`,
            {
                method: "DELETE"
            }
        );

        showToast(result.message);

        await loadWorkouts();

    } catch (error) {
        showToast(error.message, "error");
    }
}


// =====================================================
// BMI CALCULATOR
// =====================================================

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
        showToast("Enter valid weight and height.", "error");
        return;
    }

    try {

        const result = await apiRequest(
            API.bmi,
            {
                method: "POST",
                body: JSON.stringify({
                    weight,
                    height
                })
            }
        );

        const bmi = result.data;

        const box = document.getElementById(
            "bmiResult"
        );

        if (!box) return;

        box.style.display = "block";

        box.innerHTML = `
            <h3>BMI Result: ${Number(bmi.bmi).toFixed(2)}</h3>
            <p>
                Category:
                <strong>${escapeHTML(bmi.category)}</strong>
            </p>
        `;

    } catch (error) {
        showToast(error.message, "error");
    }
}


// =====================================================
// CALORIES CALCULATOR
// =====================================================

async function calculateCalories(event) {

    event.preventDefault();

    const weight = Number(
        document.getElementById("calorieWeight")?.value
    );

    const duration = Number(
        document.getElementById("calorieDuration")?.value
    );

    const met = Number(
        document.getElementById("met")?.value
    );

    if (
        !Number.isFinite(weight) ||
        !Number.isFinite(duration) ||
        !Number.isFinite(met) ||
        weight <= 0 ||
        duration <= 0 ||
        met <= 0
    ) {
        showToast(
            "Enter valid calculation values.",
            "error"
        );
        return;
    }

    try {

        const result = await apiRequest(
            API.calories,
            {
                method: "POST",
                body: JSON.stringify({
                    weight,
                    duration,
                    met
                })
            }
        );

        const calories = result.data.calories;

        const box = document.getElementById(
            "calorieResult"
        );

        if (!box) return;

        box.style.display = "block";

        box.innerHTML = `
            <h3>
                Calories Burned:
                ${Number(calories).toFixed(2)}
            </h3>

            <p>
                Estimated calories burned during exercise.
            </p>
        `;

    } catch (error) {
        showToast(error.message, "error");
    }
}


// =====================================================
// SAFE HTML OUTPUT
// =====================================================

function escapeHTML(value) {

    return String(value ?? "").replace(
        /[&<>"']/g,
        character => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#039;"
        })[character]
    );
}


// =====================================================
// MOBILE SIDEBAR
// =====================================================

function toggleSidebar() {

    const sidebar = document.getElementById(
        "sidebar"
    );

    if (sidebar) {
        sidebar.classList.toggle("open");
    }
}


// =====================================================
// INITIALIZATION
// =====================================================

document.addEventListener(
    "DOMContentLoaded",
    () => {

        const path = window.location.pathname;

        const protectedPages = [
            "/dashboard",
            "/workouts",
            "/calculators"
        ];

        if (protectedPages.includes(path)) {

            if (!requireAuth()) return;

            displayUser();

            loadCurrentUser();
        }

        if (path === "/dashboard") {
            loadDashboard();
        }

        if (path === "/workouts") {
            loadWorkouts();
        }

        const logoutButton = document.getElementById(
            "logoutButton"
        );

        if (logoutButton) {
            logoutButton.addEventListener(
                "click",
                logout
            );
        }

        const registerForm = document.getElementById(
            "registerForm"
        );

        if (registerForm) {
            registerForm.addEventListener(
                "submit",
                registerUser
            );
        }

        const loginForm = document.getElementById(
            "loginForm"
        );

        if (loginForm) {
            loginForm.addEventListener(
                "submit",
                loginUser
            );
        }

        const workoutForm = document.getElementById(
            "workoutForm"
        );

        if (workoutForm) {
            workoutForm.addEventListener(
                "submit",
                addWorkout
            );
        }

        const bmiForm = document.getElementById(
            "bmiForm"
        );

        if (bmiForm) {
            bmiForm.addEventListener(
                "submit",
                calculateBMI
            );
        }

        const calorieForm = document.getElementById(
            "calorieForm"
        );

        if (calorieForm) {
            calorieForm.addEventListener(
                "submit",
                calculateCalories
            );
        }
    }
);
