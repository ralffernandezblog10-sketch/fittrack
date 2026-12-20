# FitTrack — Vercel + TiDB Cloud

This is a web conversion of the supplied Flet/SQLite exercise and BMI tracker.
It uses Flask for the web interface and TiDB Cloud (MySQL protocol) for persistent storage.

## Included
- Registration/login with bcrypt password hashing
- Profile weight/height
- BMI calculation and category
- Exercise logging, editing and deletion
- Estimated calories, activity streak and dashboard totals
- Admin user management (username `admin`)
- `/health` database connectivity endpoint

## 1. Create TiDB Cloud database
Create a TiDB Cloud Starter/Essential cluster and a database, for example `fitness_tracker`.
From the cluster's **Connect** dialog, copy the public endpoint, port, username and password.
Use a database user with access only to this application database.

## 2. Configure Vercel environment variables
In Vercel → Project → Settings → Environment Variables, add:

- `DATABASE_URL` = `mysql+pymysql://USERNAME:PASSWORD@HOST:4000/fitness_tracker?ssl_verify_cert=true&ssl_verify_identity=true`
- `SECRET_KEY` = a long random secret value
- `FLASK_ENV` = `production`

Replace the placeholders with the exact TiDB Cloud connection details. URL-encode special characters in the username/password. Do not commit credentials to Git.

## 3. Deploy
1. Extract this ZIP.
2. Push the project folder to a GitHub repository.
3. In Vercel, select **Add New → Project** and import that repository.
4. Keep the project root at the folder containing `app.py` and `requirements.txt`.
5. Deploy. Vercel detects Flask from the dependency and loads the `app` object in `app.py`.
6. Open `https://YOUR-DOMAIN/health`. Expect `{"status":"ok","database":"connected"}`.

No custom `vercel.json` is required for the standard Flask entrypoint.

## 4. Create the admin account
Register the username `admin` through the app. It receives admin access to the Manage users page.
For a public deployment, do not let unknown visitors claim the `admin` username. Create the admin account privately before opening registration, or add an invitation/admin bootstrap mechanism before production use.

## Important notes
- This conversion replaces Flet's desktop UI with a responsive browser UI. The original dashboard capabilities are retained, but the appearance is a new web layout.
- `db.create_all()` creates missing tables; it does not migrate existing SQLite data. Existing SQLite accounts/workouts are not automatically copied. Export/import them separately if needed.
- Vercel Functions are request-driven. This app stores durable records in TiDB, not local disk.
- Set a strong `SECRET_KEY`; the development fallback is not suitable for production.
- For production, consider adding CSRF protection, rate limiting, password reset, email verification, and a controlled admin bootstrap flow.
- BMI/calorie values are estimates, not medical advice.
