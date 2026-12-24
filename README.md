# Banking System (Learning Project)

A small Flask + SQLite banking simulator for practicing authentication, account ownership, deposits, withdrawals, and transaction history. **This is an educational project, not a real banking system.** Do not use it to store real money or financial credentials.

## Requirements

- Python 3.10+
- pip

## Run locally

```bash
python -m venv .venv
# Linux/macOS
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1

pip install -r requirements.txt
```

Set a unique secret key before starting:

```bash
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
export COOKIE_SECURE=false
python app.py
```

On Windows PowerShell, use `$env:SECRET_KEY = "a-long-random-secret"` and `$env:COOKIE_SECURE = "false"` before `python app.py`.

Open http://127.0.0.1:5000.

For HTTPS deployment, set `COOKIE_SECURE=true` (the default). Never commit the secret key or database file.

## Security improvements

- Passwords are stored using Werkzeug password hashing.
- Existing legacy plaintext passwords are upgraded to hashes after the user's next successful login.
- POST requests require a session-bound CSRF token.
- Session cookies use HttpOnly and SameSite=Lax.
- Inputs are checked for positive finite transaction amounts and valid account details.
- Account and transaction queries are scoped to the authenticated user.

## Known limitations

- SQLite `create_all()` does not migrate existing database schemas.
- Financial amounts use floating-point columns; a real financial system should use integer minor units or `Decimal` with appropriate database types.
- This demo does not implement rate limiting, email verification, MFA, audit-grade immutable ledgers, concurrency-safe balance updates, or production monitoring.
- The legacy-password upgrade is transitional; force a password reset for any real deployment.
- Do not expose this app publicly without a security review and automated tests.
