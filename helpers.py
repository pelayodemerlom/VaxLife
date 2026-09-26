# AI assistance:
# This authentication helper was developed with assistance from OpenAI Codex.
# The code was reviewed, understood and manually implemented by the author.

from functools import wraps

from flask import redirect, session


def login_required(function):
    """Require an authenticated account before opening a protected route."""

    # Preserve the original route information when applying the decorator.
    @wraps(function)
    def decorated_function(*args, **kwargs):

        # Redirect visitors who do not have an account stored in the session.
        if session.get("account_id") is None:
            return redirect("/login")

        # Continue to the requested route when the account is authenticated.
        return function(*args, **kwargs)

    return decorated_function
