# Deploying to Vercel

1. Commit and push the project to GitHub.
2. In Vercel: Add New > Project, then import the repository.
3. In the project's Storage tab, add a Neon (Postgres) database. This sets `DATABASE_URL`.
4. Open the database's SQL editor and run the contents of `schema.sql`.
5. In Settings > Environment Variables, add `SECRET_KEY`, `GROQ_API_KEY` and `ADMIN_SIGNUP_CODE`.
   Generate a secret key with `python -c "import secrets; print(secrets.token_hex(32))"`.
6. Redeploy.
7. Register your admin account using the admin signup code.

## Running locally

    python -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements.txt
    copy .env.example .env    (then fill in the values)
    python app.py
