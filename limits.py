"""Rate limits stored in Postgres, so they hold across all server instances."""
from flask import request

# (number of attempts, window in seconds)
LOGIN_PER_USER = (5, 15 * 60)        # wrong passwords for one username from one address
LOGIN_PER_IP = (50, 15 * 60)         # wrong passwords from one address (a school may share it)
ADMIN_CODE_PER_IP = (5, 60 * 60)     # wrong admin signup codes
REGISTER_PER_IP = (60, 60 * 60)      # new accounts; allows a whole class to sign up
ESSAY_BURST = (5, 10 * 60)           # essays per student
ESSAY_DAILY = (20, 24 * 60 * 60)     # essays per student
ESSAY_SITE_DAILY = (500, 24 * 60 * 60)  # essays across the site, to protect the AI quota

MAX_ESSAY_CHARS = 10000


def client_ip():
    # Vercel sets this header itself, so visitors cannot fake it there
    forwarded = request.headers.get('x-forwarded-for', '')
    return forwarded.split(',')[0].strip() or request.remote_addr or 'unknown'


def take(conn, *rules):
    """Record one attempt against each (key, (limit, window)) rule.

    Returns the ids of the recorded attempts, or None, recording nothing, if any limit is reached.
    Commits on the connection, so call it when there are no other unsaved changes.
    """
    conn.execute("DELETE FROM attempts WHERE created_at < now() - interval '1 day'")
    # Lock in a fixed order so parallel requests cannot slip past a limit or deadlock.
    # The locks are released by the commit below.
    for key, _ in sorted(rules):
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (key,))
    for key, (limit, window) in rules:
        row = conn.execute(
            "SELECT count(*) AS used FROM attempts "
            "WHERE key = %s AND created_at > now() - make_interval(secs => %s)",
            (key, window)
        ).fetchone()
        if row['used'] >= limit:
            conn.commit()
            return None
    ids = [
        conn.execute("INSERT INTO attempts (key) VALUES (%s) RETURNING id", (key,)).fetchone()['id']
        for key, _ in rules
    ]
    conn.commit()
    return ids


def give_back(conn, ids):
    """Forget attempts that should not count, such as a successful login."""
    conn.execute("DELETE FROM attempts WHERE id = ANY(%s)", (ids,))
    conn.commit()


def forget(conn, key):
    conn.execute("DELETE FROM attempts WHERE key = %s", (key,))
    conn.commit()
