from flask import (
    Blueprint,
    current_app,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

bp = Blueprint("admin", __name__, url_prefix="/admin")

# Each setting is editable independently (granular by design).
EDITABLE = [
    "agent_system_prompt",
    "customer_system_prompt",
    "system_prompt",
    "grading_rubric",
]

MIN_PASSWORD_LEN = 6


def _render(**extra):
    store = current_app.settings
    creds = current_app.credentials
    return render_template(
        "admin.html",
        settings={k: store.get(k) for k in EDITABLE},
        users=creds.list_users(),
        **extra,
    )


@bp.route("/", methods=["GET", "POST"])
def index():
    store = current_app.settings
    if request.method == "POST":
        key = request.form.get("key", "")
        if key in EDITABLE:  # trust boundary: only allow known keys
            store.set(key, request.form.get("value", ""))
        return redirect(url_for("admin.index"))
    return _render()


@bp.route("/password", methods=["POST"])
def change_password():
    creds = current_app.credentials
    user = session.get("user")
    current = request.form.get("current_password", "")
    new = request.form.get("new_password", "")
    confirm = request.form.get("confirm_password", "")

    if not creds.verify(user, current):
        return _render(pw_error="Current password is incorrect."), 400
    if len(new) < MIN_PASSWORD_LEN:
        return _render(
            pw_error=f"New password must be at least {MIN_PASSWORD_LEN} characters."
        ), 400
    if new != confirm:
        return _render(pw_error="New passwords do not match."), 400

    creds.set_password(new, username=user)
    return _render(pw_success="Password updated.")


@bp.route("/users/add", methods=["POST"])
def add_user():
    creds = current_app.credentials
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    if not username:
        return _render(user_error="Username is required."), 400
    if len(password) < MIN_PASSWORD_LEN:
        return _render(user_error=f"Password must be at least {MIN_PASSWORD_LEN} characters."), 400
    if username in creds.list_users():
        return _render(user_error=f"User '{username}' already exists."), 400
    creds.set_password(password, username=username)
    return _render(user_success=f"User '{username}' created.")


@bp.route("/users/reset", methods=["POST"])
def reset_user_password():
    creds = current_app.credentials
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    if username not in creds.list_users():
        return _render(user_error=f"User '{username}' not found."), 400
    if len(password) < MIN_PASSWORD_LEN:
        return _render(user_error=f"Password must be at least {MIN_PASSWORD_LEN} characters."), 400
    creds.set_password(password, username=username)
    return _render(user_success=f"Password reset for '{username}'.")


@bp.route("/users/delete", methods=["POST"])
def delete_user():
    creds = current_app.credentials
    username = request.form.get("username", "").strip()
    current_user = session.get("user")
    if username == current_user:
        return _render(user_error="You cannot delete your own account."), 400
    if not creds.delete_user(username):
        return _render(user_error=f"User '{username}' not found."), 400
    return _render(user_success=f"User '{username}' deleted.")
