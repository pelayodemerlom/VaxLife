# AI assistance disclosure:
# OpenAI Codex helped structure the Flask routes, authentication,
# server-side validation and profile-ownership controls in this file.
# Pelayo reviewed, understood and manually implemented the code.

import os
import re
import secrets
import time
from datetime import date
from pathlib import Path
from tempfile import gettempdir

from cs50 import SQL
from flask import Flask, jsonify, redirect, render_template, request, session, url_for
from flask_session import Session
from werkzeug.security import check_password_hash, generate_password_hash

from decision_engine import validate_vaccination
from evidence_engine import get_vaccine_evidence
from helpers import login_required
from cs50p_project.project import prepare_options, search_by_prefix


# Create the Flask application.
app = Flask(__name__)


# Configure a safe, temporary public demonstration environment. The original
# CS50 submission remains untouched in the final backup archive.
BASE_DIR = Path(__file__).resolve().parent
DEMO_MODE = os.environ.get("VAXLIFE_DEMO_MODE", "1") == "1"
DEMO_ACCOUNT_SUFFIX = "@demo.vaxlife.invalid"
DEMO_ACCOUNT_MAX_AGE_SECONDS = 12 * 60 * 60
DEMO_MAX_ACTIVE_ACCOUNTS = int(
    os.environ.get("VAXLIFE_MAX_ACTIVE_ACCOUNTS", "200")
)
DEMO_MAX_PROFILES_PER_ACCOUNT = 5

database_setting = os.environ.get("VAXLIFE_DATABASE_PATH")
if database_setting:
    database_path = Path(database_setting)
    if not database_path.is_absolute():
        database_path = BASE_DIR / database_path
else:
    database_path = BASE_DIR / (
        "vaxlife_runtime.db" if DEMO_MODE else "vaxlife.db"
    )

session_directory = Path(gettempdir()) / "vaxlife_flask_session"
session_directory.mkdir(parents=True, exist_ok=True)

app.config["SECRET_KEY"] = os.environ.get(
    "SECRET_KEY",
    secrets.token_hex(32),
)

# Store session information on the server using the CS50 Finance pattern.
app.config["SESSION_PERMANENT"] = False
app.config["SESSION_TYPE"] = "filesystem"
app.config["SESSION_FILE_DIR"] = str(session_directory)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = (
    os.environ.get("VAXLIFE_SECURE_COOKIES", "0") == "1"
)
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024
Session(app)


# Connect the application to the selected VaxLife database.
db = SQL(f"sqlite:///{database_path.resolve().as_posix()}")


# Load the VaxLife 2.0 Evidence Search catalogue once at startup.
catalog_path = BASE_DIR / "cs50p_project" / "catalog.json"
evidence_search_options = prepare_options(catalog_path)


@app.context_processor
def inject_demo_context():
    """Make the public-demo state available to every template."""

    return {
        "demo_mode": DEMO_MODE,
        "demo_session": bool(session.get("demo_account")),
    }


@app.after_request
def add_security_headers(response):
    """Apply baseline browser protections to every response."""

    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = (
        "camera=(), geolocation=(), microphone=()"
    )
    return response


def delete_account_data(account_id):
    """Delete one account and its dependent user-created records."""

    profiles = db.execute(
        """
        SELECT id
        FROM profiles
        WHERE account_id = ?
        """,
        account_id,
    )

    for profile in profiles:
        profile_id = profile["id"]

        db.execute(
            "DELETE FROM reminders WHERE profile_id = ?",
            profile_id,
        )
        db.execute(
            "DELETE FROM vaccination_records WHERE profile_id = ?",
            profile_id,
        )

    db.execute(
        "DELETE FROM profiles WHERE account_id = ?",
        account_id,
    )
    db.execute(
        "DELETE FROM accounts WHERE id = ?",
        account_id,
    )


def remove_expired_demo_accounts():
    """Remove abandoned temporary accounts older than twelve hours."""

    cutoff = int(time.time()) - DEMO_ACCOUNT_MAX_AGE_SECONDS
    demo_accounts = db.execute(
        """
        SELECT id, email
        FROM accounts
        WHERE email LIKE ?
        """,
        f"demo-%{DEMO_ACCOUNT_SUFFIX}",
    )

    for account in demo_accounts:
        local_part = account["email"].split("@", 1)[0]
        try:
            timestamp_text = local_part.split("-", 2)[1]
            created_at = int(timestamp_text)
        except (IndexError, TypeError, ValueError):
            continue

        if created_at < cutoff:
            delete_account_data(account["id"])


def make_room_for_demo_account():
    """Keep the disposable database bounded under repeated public use."""

    demo_accounts = db.execute(
        """
        SELECT id
        FROM accounts
        WHERE email LIKE ?
        ORDER BY id
        """,
        f"demo-%{DEMO_ACCOUNT_SUFFIX}",
    )

    accounts_to_remove = (
        len(demo_accounts) - DEMO_MAX_ACTIVE_ACCOUNTS + 1
    )

    for account in demo_accounts[:max(accounts_to_remove, 0)]:
        delete_account_data(account["id"])


def get_supported_clinical_profiles():
    """Return the clinical profiles currently supported by VaxLife."""

    # Read supported profiles from SQLite instead of hard-coding their IDs.
    return db.execute(
        """
        SELECT id, profile_category
        FROM clinical_profiles
        WHERE is_supported = ?
        ORDER BY id
        """,
        1,
    )


@app.route("/")
def index():
    """Display the VaxLife Home page."""

    return render_template("index.html")


@app.route("/healthz")
def healthz():
    """Provide a lightweight hosting-platform health check."""

    return {"status": "ok"}


@app.route("/demo/start", methods=["POST"])
def start_demo():
    """Create an isolated temporary account without collecting identity data."""

    if not DEMO_MODE:
        return redirect(url_for("register"))

    if session.get("account_id") and session.get("demo_account"):
        return redirect(url_for("account"))

    session.clear()
    remove_expired_demo_accounts()
    make_room_for_demo_account()

    created_at = int(time.time())
    token = secrets.token_hex(8)
    email = f"demo-{created_at}-{token}{DEMO_ACCOUNT_SUFFIX}"
    password_hash = generate_password_hash(secrets.token_urlsafe(32))

    account_id = db.execute(
        """
        INSERT INTO accounts (account_name, email, password_hash)
        VALUES (?, ?, ?)
        """,
        "Demo visitor",
        email,
        password_hash,
    )

    session["account_id"] = account_id
    session["demo_account"] = True

    return redirect(url_for("create_profile"))


@app.route("/register", methods=["GET", "POST"])
def register():
    """Create a new VaxLife account."""

    if DEMO_MODE:
        return redirect(url_for("vaccination_record_access"))

    # Process the submitted form only when the request uses POST.
    if request.method == "POST":

        # Read the form fields and remove unnecessary surrounding spaces.
        account_name = request.form.get("account_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirmation = request.form.get("confirmation", "")

        # Require an account name.
        if not account_name:
            return render_template(
                "register.html",
                error="Please enter an account name.",
                account_name=account_name,
                email=email,
            )

        # Require a basic valid email format.
        if not email or email.count("@") != 1:
            return render_template(
                "register.html",
                error="Please enter a valid email address.",
                account_name=account_name,
                email=email,
            )

        # Require a password of at least eight characters.
        if len(password) < 8:
            return render_template(
                "register.html",
                error="Your password must contain at least 8 characters.",
                account_name=account_name,
                email=email,
            )

        # Require the password and confirmation to match.
        if password != confirmation:
            return render_template(
                "register.html",
                error="The passwords do not match.",
                account_name=account_name,
                email=email,
            )

        # Check the database before trying to create a duplicate account.
        existing_account = db.execute(
            """
            SELECT id
            FROM accounts
            WHERE email = ?
            """,
            email,
        )

        if existing_account:
            return render_template(
                "register.html",
                error="An account with this email already exists.",
                account_name=account_name,
                email=email,
            )

        # Convert the password into a secure hash before storing it.
        password_hash = generate_password_hash(password)

        # Insert only the validated account data using SQL parameters.
        db.execute(
            """
            INSERT INTO accounts (account_name, email, password_hash)
            VALUES (?, ?, ?)
            """,
            account_name,
            email,
            password_hash,
        )

        # Send the new user to the login page after registration.
        return redirect(url_for("login", registered="1"))

    # Display an empty form when the user visits with GET.
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    """Authenticate an existing VaxLife account."""

    if DEMO_MODE:
        return redirect(url_for("vaccination_record_access"))

    # Forget any account left in the current browser session.
    session.clear()

    # Process credentials only when the login form is submitted.
    if request.method == "POST":

        # Read and normalize the submitted credentials.
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        # Require both login fields.
        if not email or not password:
            return render_template(
                "login.html",
                error="Please enter your email and password.",
                email=email,
            )

        # Find the account associated with the submitted email.
        accounts = db.execute(
            """
            SELECT id, account_name, email, password_hash
            FROM accounts
            WHERE email = ?
            """,
            email,
        )

        # Use one generic error so we do not reveal whether an email exists.
        if len(accounts) != 1 or not check_password_hash(
            accounts[0]["password_hash"],
            password,
        ):
            return render_template(
                "login.html",
                error="Invalid email or password.",
                email=email,
            )

        # Remember the authenticated account for future requests.
        session["account_id"] = accounts[0]["id"]

        # Send the authenticated user to the protected account page.
        return redirect("/account")

    # Display an empty login form for a GET request.
    return render_template("login.html")


@app.route("/account")
@login_required
def account():
    """Display the authenticated account and its profiles."""

    # Load only the account identified by the current session.
    accounts = db.execute(
        """
        SELECT id, account_name, email
        FROM accounts
        WHERE id = ?
        """,
        session["account_id"],
    )

    # Load only profiles that belong to the authenticated account.
    profiles = db.execute(
        """
        SELECT
            profiles.id,
            profiles.name,
            profiles.date_of_birth,
            profiles.relationship,
            clinical_profiles.profile_category
        FROM profiles
        JOIN clinical_profiles
            ON profiles.clinical_profile_id = clinical_profiles.id
        WHERE profiles.account_id = ?
        ORDER BY profiles.name
        """,
        session["account_id"],
    )

    # Pass the account and its profiles to the protected page.
    return render_template(
        "account.html",
        account=accounts[0],
        profiles=profiles,
    )


@app.route(
    "/profiles/<int:profile_id>/vaccinations/"
    "<int:record_id>/delete",
    methods=["POST"],
)
@login_required
def delete_vaccination_record(profile_id, record_id):
    """Delete one vaccination record owned by the current account."""

    profile = get_authorized_vaccination_profile(profile_id)

    if profile is None:
        return redirect("/account")

    records = db.execute(
        """
        SELECT vaccination_records.id
        FROM vaccination_records
        JOIN profiles
            ON vaccination_records.profile_id = profiles.id
        WHERE vaccination_records.id = ?
          AND vaccination_records.profile_id = ?
          AND profiles.account_id = ?
        """,
        record_id,
        profile_id,
        session["account_id"],
    )

    if records:
        db.execute(
            """
            DELETE FROM vaccination_records
            WHERE id = ?
              AND profile_id = ?
            """,
            record_id,
            profile_id,
        )

    return redirect(
        url_for(
            "vaccination_history_placeholder",
            profile_id=profile_id,
        )
    )


@app.route(
    "/profiles/<int:profile_id>/delete",
    methods=["POST"],
)
@login_required
def delete_profile(profile_id):
    """Delete one owned profile and its associated personal data."""

    profile = get_authorized_vaccination_profile(profile_id)

    if profile is None:
        return redirect("/account")

    db.execute(
        """
        DELETE FROM reminders
        WHERE profile_id = ?
        """,
        profile_id,
    )

    db.execute(
        """
        DELETE FROM vaccination_records
        WHERE profile_id = ?
        """,
        profile_id,
    )

    db.execute(
        """
        DELETE FROM profiles
        WHERE id = ?
          AND account_id = ?
        """,
        profile_id,
        session["account_id"],
    )

    return redirect("/account")


@app.route("/profiles/create", methods=["GET", "POST"])
@login_required
def create_profile():
    """Create a profile inside the authenticated account."""

    # Query the supported clinical profiles for the controlled selector.
    clinical_profiles = get_supported_clinical_profiles()

    # Define the only sex and relationship values accepted by Python.
    allowed_sexes = [
        "Female",
        "Male",
        "Prefer not to say",
    ]

    allowed_relationships = [
        "Self",
        "Child",
        "Partner",
        "Other family member",
    ]

    # Validate and create the profile only after a POST request.
    if request.method == "POST":

        # Read every user-controlled profile field.
        name = request.form.get("name", "").strip()
        date_of_birth = request.form.get("date_of_birth", "")
        sex = request.form.get("sex", "")
        relationship = request.form.get("relationship", "")
        clinical_profile_value = request.form.get("clinical_profile_id", "")
        sexual_risk_value = request.form.get("sexual_risk", "")
        low_cd4_value = request.form.get("low_cd4", "")

        # Preserve non-sensitive values if validation fails.
        form_data = dict(request.form)

        # Prepare the variables used during validation.
        error = None
        selected_clinical_profile = None
        parsed_date_of_birth = None

        # Keep each disposable visitor account intentionally small.
        if DEMO_MODE:
            profile_count = db.execute(
                """
                SELECT COUNT(*) AS total
                FROM profiles
                WHERE account_id = ?
                """,
                session["account_id"],
            )[0]["total"]

            if profile_count >= DEMO_MAX_PROFILES_PER_ACCOUNT:
                error = (
                    "This temporary demo supports up to five profiles "
                    "per visitor."
                )

        # Require the person's name.
        if not name:
            error = "Please enter the profile name."

        # Validate the date and prevent dates in the future.
        if error is None:
            try:
                parsed_date_of_birth = date.fromisoformat(date_of_birth)

                if parsed_date_of_birth > date.today():
                    error = "Date of birth cannot be in the future."

            except ValueError:
                error = "Please enter a valid date of birth."

        # Accept only the agreed sex values.
        if error is None and sex not in allowed_sexes:
            error = "Please select a valid sex option."

        # Accept only the agreed relationship values.
        if error is None and relationship not in allowed_relationships:
            error = "Please select a valid relationship."

        # Convert the submitted clinical-profile ID to an integer.
        if error is None:
            try:
                clinical_profile_id = int(clinical_profile_value)
            except ValueError:
                error = "Please select a valid clinical profile."

        # Confirm that the ID belongs to a currently supported profile.
        if error is None:
            for clinical_profile in clinical_profiles:
                if clinical_profile["id"] == clinical_profile_id:
                    selected_clinical_profile = clinical_profile
                    break

            if selected_clinical_profile is None:
                error = "Please select a supported clinical profile."

        # Accept only the agreed Yes or No sexual-risk values.
        if error is None and sexual_risk_value not in ["0", "1"]:
            error = "Please select a valid sexual-risk option."

        if error is None:
            sexual_risk = int(sexual_risk_value)

        # Require CD4 information only for Adult Living with HIV.
        if (
            error is None
            and selected_clinical_profile["profile_category"]
            == "Adult Living with HIV"
        ):
            if low_cd4_value not in ["0", "1"]:
                error = "Please select the relevant CD4 range."
            else:
                low_cd4 = int(low_cd4_value)

        # Store the neutral default when CD4 is irrelevant.
        if (
            error is None
            and selected_clinical_profile["profile_category"]
            != "Adult Living with HIV"
        ):
            low_cd4 = 0

        # Return the form with one clear error if validation fails.
        if error:
            return render_template(
                "create_profile.html",
                clinical_profiles=clinical_profiles,
                error=error,
                form=form_data,
            )

        # Associate the new profile with the authenticated account.
        db.execute(
            """
            INSERT INTO profiles (
                account_id,
                clinical_profile_id,
                name,
                date_of_birth,
                sex,
                relationship,
                country,
                region,
                sexual_risk,
                low_cd4
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            session["account_id"],
            clinical_profile_id,
            name,
            parsed_date_of_birth.isoformat(),
            sex,
            relationship,
            "Spain",
            "National",
            sexual_risk,
            low_cd4,
        )

        # Return to the account area after profile creation.
        return redirect("/account")

    # Display an empty controlled form for a GET request.
    return render_template(
        "create_profile.html",
        clinical_profiles=clinical_profiles,
        form={},
    )


@app.route("/profiles/<int:profile_id>")
@login_required
def profile(profile_id):
    """Display one profile belonging to the authenticated account."""

    # AI assistance disclosure:
    # OpenAI Codex provided additional guidance for the dynamic URL
    # parameter and the profile-ownership query used in this route.

    # Load the requested profile only if it belongs to the active account.
    profiles = db.execute(
        """
        SELECT
            profiles.id,
            profiles.name,
            profiles.date_of_birth,
            profiles.sex,
            profiles.relationship,
            profiles.country,
            profiles.region,
            profiles.sexual_risk,
            profiles.low_cd4,
            clinical_profiles.profile_category
        FROM profiles
        JOIN clinical_profiles
            ON profiles.clinical_profile_id = clinical_profiles.id
        WHERE profiles.id = ?
          AND profiles.account_id = ?
        """,
        profile_id,
        session["account_id"],
    )

    # Return to the account page when the profile is absent or unauthorized.
    if len(profiles) != 1:
        return redirect("/account")

    # Pass the authorized profile to its individual page.
    return render_template(
        "profile.html",
        profile=profiles[0],
    )



def prepare_calendar_presentation(rules):
    """
    Keep every vaccine series together and order series by starting age.

    Presentation only: clinical rules, records, statuses, reminders and
    Decision Engine results are not modified.
    """

    groups = {}

    for position, rule in enumerate(rules):
        vaccine_id = rule["vaccine_id"]

        if vaccine_id not in groups:
            groups[vaccine_id] = {
                "first_position": position,
                "short_name": rule["short_name"],
                "rules": [],
            }

        groups[vaccine_id]["rules"].append(rule)

    def age_value(rule):
        value = rule["minimum_age_months"]
        return 0 if value is None else value

    def dose_value(rule):
        label = rule["dose_label"].strip().lower()
        match = re.match(r"^dose\s+(\d+)$", label)

        if match:
            return (0, int(match.group(1)))

        if "primary" in label:
            return (1, label)

        if "booster" in label:
            return (2, label)

        if "seasonal" in label:
            return (3, label)

        return (4, label)

    ordered_groups = []

    for vaccine_id, group in groups.items():
        group["vaccine_id"] = vaccine_id
        group["start_age"] = min(
            age_value(rule)
            for rule in group["rules"]
        )

        group["rules"].sort(
            key=lambda rule: (
                dose_value(rule),
                age_value(rule),
                rule["rule_id"],
            )
        )

        ordered_groups.append(group)

    ordered_groups.sort(
        key=lambda group: (
            group["start_age"],
            group["first_position"],
            group["short_name"].lower(),
        )
    )

    result = []

    for group in ordered_groups:
        palette = ((group["vaccine_id"] - 1) % 5) + 1
        last_position = len(group["rules"]) - 1

        for position, rule in enumerate(group["rules"]):
            rule["calendar_palette"] = palette
            rule["calendar_group_first"] = position == 0
            rule["calendar_group_last"] = position == last_position
            result.append(rule)

    return result


# Display the public Vaccination Calendars area.
@app.route("/vaccination-calendars")
def vaccination_calendars():
    """Display the public vaccination calendars."""

    # Read the clinical profiles currently supported by VaxLife.
    clinical_profiles = get_supported_clinical_profiles()

    selected_profile = None
    public_calendar_rules = []
    error = None

    # Read the optional profile selected through the public GET form.
    clinical_profile_value = request.args.get(
        "clinical_profile_id",
        "",
    )

    if clinical_profile_value:
        try:
            clinical_profile_id = int(clinical_profile_value)
        except ValueError:
            error = "Please select a valid clinical profile."
        else:
            # Accept only a profile explicitly supported by VaxLife.
            for clinical_profile in clinical_profiles:
                if clinical_profile["id"] == clinical_profile_id:
                    selected_profile = clinical_profile
                    break

            if selected_profile is None:
                error = "Please select a supported clinical profile."

    # Build the general public calendar only after a valid selection.
    #
    # This route reads recommendation rules but does not execute the
    # Decision Engine because no personal profile is being evaluated.
    if selected_profile is not None:
        public_calendar_rules = db.execute(
            """
            SELECT
                recommendation_rules.id AS rule_id,
                recommendation_rules.vaccine_id,
                vaccines.short_name,
                vaccines.vaccine_name,
                recommendation_rules.dose_label,
                recommendation_rules.minimum_age_months,
                recommendation_rules.maximum_age_months,
                recommendation_rules.maximum_age_weeks,
                recommendation_rules.minimum_interval_days,
                recommendation_rules.seasonal,
                recommendation_rules.season_start_month,
                recommendation_rules.season_end_month,
                recommendation_rules.requires_sexual_risk,
                recommendation_rules.requires_low_cd4
            FROM recommendation_rules
            JOIN vaccines
                ON recommendation_rules.vaccine_id = vaccines.id
            WHERE recommendation_rules.clinical_profile_id = ?
            ORDER BY
                COALESCE(
                    recommendation_rules.minimum_age_months,
                    0
                ),
                recommendation_rules.id
            """,
            selected_profile["id"],
        )

        month_names = (
            "",
            "January",
            "February",
            "March",
            "April",
            "May",
            "June",
            "July",
            "August",
            "September",
            "October",
            "November",
            "December",
        )

        # Convert a total number of months into readable years and months.
        def format_age_in_months(total_months):
            years = total_months // 12
            remaining_months = total_months % 12
            age_parts = []

            if years:
                year_word = "year" if years == 1 else "years"
                age_parts.append(f"{years} {year_word}")

            if remaining_months:
                month_word = (
                    "month"
                    if remaining_months == 1
                    else "months"
                )
                age_parts.append(
                    f"{remaining_months} {month_word}"
                )

            if not age_parts:
                return "0 months"

            return " ".join(age_parts)

        # Prepare readable conditions for each public calendar row.
        for rule in public_calendar_rules:
            conditions = []

            minimum_age = rule["minimum_age_months"]

            if minimum_age is not None:
                if minimum_age == 0:
                    conditions.append("From birth")
                else:
                    conditions.append(
                        "Minimum age: "
                        f"{format_age_in_months(minimum_age)}"
                    )

            maximum_age = rule["maximum_age_months"]

            if maximum_age is not None:
                conditions.append(
                    "Maximum age: "
                    f"{format_age_in_months(maximum_age)}"
                )

            maximum_weeks = rule["maximum_age_weeks"]

            if maximum_weeks is not None:
                week_word = (
                    "week"
                    if maximum_weeks == 1
                    else "weeks"
                )
                conditions.append(
                    f"Maximum age: {maximum_weeks} {week_word}"
                )

            minimum_interval = rule["minimum_interval_days"]

            if minimum_interval is not None:
                day_word = (
                    "day"
                    if minimum_interval == 1
                    else "days"
                )
                conditions.append(
                    "Minimum interval: "
                    f"{minimum_interval} {day_word}"
                )

            if rule["seasonal"] == 1:
                start_month = rule["season_start_month"]
                end_month = rule["season_end_month"]

                if start_month is not None and end_month is not None:
                    conditions.append(
                        "Seasonal: "
                        f"{month_names[start_month]}–"
                        f"{month_names[end_month]}"
                    )
                else:
                    conditions.append("Seasonal vaccination")

            if rule["requires_sexual_risk"] == 1:
                conditions.append(
                    "Requires the sexual-risk condition"
                )

            if rule["requires_low_cd4"] == 1:
                conditions.append(
                    "Requires the low-CD4 condition"
                )

            if not conditions:
                conditions.append(
                    "No additional conditions specified"
                )

            rule["display_conditions"] = conditions

    # The public Healthy Adult calendar starts its visible HPV
    # pathways at age 19. The age-18 catch-up rule remains available
    # to the personalised Decision Engine.
    if selected_profile and selected_profile["id"] == 2:
        public_calendar_rules = [
            rule
            for rule in public_calendar_rules
            if not (
                rule["short_name"] == "HPV"
                and rule["dose_label"] == "Dose 1"
                and rule["minimum_age_months"] == 216
                and rule["maximum_age_months"] == 227
            )
        ]

    public_calendar_rules = prepare_calendar_presentation(
        public_calendar_rules
    )

    return render_template(
        "vaccination_calendars.html",
        clinical_profiles=clinical_profiles,
        selected_profile=selected_profile,
        public_calendar_rules=public_calendar_rules,
        error=error,
    )

# Display the public VaxLife Evidence Engine.
@app.route("/safety-risks")
def safety_risks():
    """Display every vaccine available in the VaxLife Evidence Engine."""

    # Load every vaccine that has an Evidence Fingerprint.
    vaccines = db.execute(
        """
        SELECT id, short_name, vaccine_name
        FROM vaccines
        """
    )

    # Read the supported clinical memberships from the existing
    # recommendation rules. Evidence and recommendation logic remain separate.
    membership_rows = db.execute(
        """
        SELECT DISTINCT
            recommendation_rules.vaccine_id,
            clinical_profiles.id AS clinical_profile_id,
            clinical_profiles.profile_category
        FROM recommendation_rules
        JOIN clinical_profiles
            ON recommendation_rules.clinical_profile_id = clinical_profiles.id
        WHERE clinical_profiles.is_supported = ?
        ORDER BY clinical_profiles.id
        """,
        1,
    )

    # Group the clinical memberships under their corresponding vaccine.
    memberships_by_vaccine = {}

    for membership in membership_rows:
        vaccine_id = membership["vaccine_id"]

        if vaccine_id not in memberships_by_vaccine:
            memberships_by_vaccine[vaccine_id] = []

        memberships_by_vaccine[vaccine_id].append(
            {
                "id": membership["clinical_profile_id"],
                "name": membership["profile_category"],
            }
        )

    # Attach presentation metadata without modifying the database.
    for vaccine in vaccines:
        vaccine["memberships"] = memberships_by_vaccine.get(
            vaccine["id"],
            [],
        )

    # Pelayo defined the presentation hierarchy:
    # Healthy Child first, Healthy Adult second and
    # Adult Living with HIV last.
    #
    # A vaccine shared by several groups is shown only once and is placed
    # according to the first group in that hierarchy to which it belongs.
    # Vaccines within the same group are ordered alphabetically.
    vaccines.sort(
        key=lambda vaccine: (
            min(
                (
                    membership["id"]
                    for membership in vaccine["memberships"]
                ),
                default=999,
            ),
            vaccine["short_name"].lower(),
        )
    )

    return render_template(
        "safety_risks.html",
        vaccines=vaccines,
    )

# Display the Evidence Fingerprint for one selected vaccine.
@app.route("/vaccines/<int:vaccine_id>/safety-risks")
def vaccine_safety_risks(vaccine_id):
    """Display one vaccine's resolved Evidence Fingerprint."""

    clinical_profile_id = None
    selected_profile = None

    # Preserve an optional clinical-profile context when the user arrives
    # from a personalized or profile-specific area of VaxLife.
    clinical_profile_value = request.args.get(
        "clinical_profile_id",
        "",
    )

    if clinical_profile_value:
        try:
            clinical_profile_id = int(clinical_profile_value)
        except ValueError:
            return redirect(url_for("safety_risks"))

        supported_profiles = get_supported_clinical_profiles()

        for clinical_profile in supported_profiles:
            if clinical_profile["id"] == clinical_profile_id:
                selected_profile = clinical_profile
                break

        if selected_profile is None:
            return redirect(url_for("safety_risks"))

    evidence_fingerprint = get_vaccine_evidence(
        db,
        vaccine_id,
        clinical_profile_id,
    )

    # Return to the library when the submitted vaccine does not exist.
    if evidence_fingerprint is None:
        return redirect(url_for("safety_risks"))

    return render_template(
        "vaccine_safety_risks.html",
        evidence_fingerprint=evidence_fingerprint,
        selected_profile=selected_profile,
    )


# Display the public frequently asked questions area.
@app.route("/faq")
def faq():
    """Display the public FAQ page."""

    return render_template("faq.html")


@app.route("/knowledge")
def knowledge():
    """Display the VaxLife Knowledge Engine."""

    return render_template("knowledge.html")


@app.route("/knowledge/search")
def evidence_search():
    """Display the public Evidence Search interface."""

    return render_template("evidence_search.html")


@app.route("/api/evidence-search")
def evidence_search_api():
    """Return matching Evidence Fingerprint links as JSON."""

    suggestions = search_by_prefix(
        request.args.get("q", ""),
        evidence_search_options,
    )

    return jsonify(
        [
            {
                "label": suggestion["label"],
                "url": url_for(
                    "vaccine_safety_risks",
                    vaccine_id=suggestion["vaccine_id"],
                ),
            }
            for suggestion in suggestions
        ]
    )


# Display the public information about VaxLife.
@app.route("/about")
def about():
    """Display the public About page."""

    return render_template("about.html")

# Display the public entry page for Personal Vaccination Record.
@app.route("/vaccination-record")
def vaccination_record_access():
    """Explain the two available account-access paths."""

    # This page is deliberately public, even when a session already exists.
    return render_template("vaccination_record_access.html")


@app.route("/profiles/<int:profile_id>/vaccination-record")
@login_required
def personal_vaccination_record(profile_id):
    """Display the vaccination-record area for an authorized profile."""

    # AI assistance disclosure:
    # OpenAI Codex helped structure this dynamic protected route.
    # Pelayo reviewed, understood and manually implemented the code.

    # Find the profile only when it belongs to the authenticated account.
    profiles = db.execute(
        """
        SELECT
            profiles.id,
            profiles.name,
            clinical_profiles.profile_category
        FROM profiles
        JOIN clinical_profiles
            ON profiles.clinical_profile_id = clinical_profiles.id
        WHERE profiles.id = ?
          AND profiles.account_id = ?
        """,
        profile_id,
        session["account_id"],
    )

    # Prevent access to absent profiles or profiles from another account.
    if len(profiles) != 1:
        return redirect("/account")

    # Display the prepared entry point for the selected profile.
    return render_template(
        "vaccination_record.html",
        profile=profiles[0],
    )

def get_authorized_vaccination_profile(profile_id):
    """Return a profile only when it belongs to the active account."""

    # Reuse one ownership check for every vaccination-area action.
    #
    # The Decision Engine needs the date of birth and the two structured
    # clinical conditions, but it does not need previous vaccinations.
    profiles = db.execute(
        """
        SELECT
            profiles.id,
            profiles.name,
            profiles.clinical_profile_id,
            profiles.date_of_birth,
            profiles.sexual_risk,
            profiles.low_cd4,
            clinical_profiles.profile_category
        FROM profiles
        JOIN clinical_profiles
            ON profiles.clinical_profile_id = clinical_profiles.id
        WHERE profiles.id = ?
          AND profiles.account_id = ?
        """,
        profile_id,
        session["account_id"],
    )

    # Return nothing when the profile is absent or unauthorized.
    if len(profiles) != 1:
        return None

    return profiles[0]


def get_profile_vaccination_options(clinical_profile_id):
    """Return the controlled vaccine and dose options for one profile."""

    # Reuse the same database-driven options in both Engine functions:
    #
    # 1. Check a vaccination.
    # 2. Record a vaccination.
    #
    # Pelayo defined that both functions must use the same VaxLife Decision Engine
    # and the same controlled vaccine/dose information.
    return db.execute(
        """
        SELECT DISTINCT
            vaccines.id AS vaccine_id,
            vaccines.vaccine_name,
            vaccines.short_name,
            recommendation_rules.dose_label
        FROM recommendation_rules
        JOIN vaccines
            ON recommendation_rules.vaccine_id = vaccines.id
        WHERE recommendation_rules.clinical_profile_id = ?
        ORDER BY vaccines.short_name, recommendation_rules.dose_label
        """,
        clinical_profile_id,
    )


@app.route(
    "/profiles/<int:profile_id>/vaccinations/check",
    methods=["GET", "POST"],
)
@login_required
def check_vaccination(profile_id):
    """Check one vaccination without creating a vaccination record."""

    # -------------------------------------------------------------
    # PURPOSE OF THIS ROUTE
    # -------------------------------------------------------------
    #
    # Pelayo defined the product pivot that allows the user to ask:
    #
    # "Does this vaccination apply to my circumstances?"
    #
    # The route reuses the existing Decision Engine. Its result is
    # informational only and this function contains no INSERT.
    #
    # OpenAI Codex helped adapt the existing recording pattern to this
    # additional informational use. Pelayo reviews, understands and
    # manually implements the code.

    # Confirm that the profile belongs to the authenticated account.
    profile = get_authorized_vaccination_profile(profile_id)

    if profile is None:
        return redirect("/account")

    # Use exactly the same controlled vaccine/dose combinations as the
    # existing recording form.
    vaccination_options = get_profile_vaccination_options(
        profile["clinical_profile_id"]
    )

    # A GET request displays an empty checking form.
    if request.method == "GET":
        return render_template(
            "check_vaccination.html",
            profile=profile,
            vaccination_options=vaccination_options,
            form={},
            decision=None,
        )

    # -------------------------------------------------------------
    # PROCESS THE INFORMATIONAL CHECK
    # -------------------------------------------------------------

    vaccine_value = request.form.get("vaccine_id", "")
    dose_label = request.form.get("dose_label", "").strip()

    # Preserve both controlled values on the result page.
    form_data = dict(request.form)

    error = None
    vaccine_id = None

    # Never trust an ID merely because it came from an HTML selector.
    try:
        vaccine_id = int(vaccine_value)
    except (TypeError, ValueError):
        error = "Please select a valid vaccine."

    if error is None and not dose_label:
        error = "Please select a valid dose."

    # If the basic form is invalid, do not call the Decision Engine.
    if error:
        return render_template(
            "check_vaccination.html",
            profile=profile,
            vaccination_options=vaccination_options,
            form=form_data,
            decision=None,
            error=error,
        )

    # -------------------------------------------------------------
    # CALL THE EXISTING DECISION ENGINE
    # -------------------------------------------------------------
    #
    # The same function used before recording a vaccination now also
    # supports an informational check.
    #
    # No clinical logic is duplicated in this Flask route.
    decision = validate_vaccination(
        db,
        profile,
        vaccine_id,
        dose_label,
        date.today(),
    )

    # Display the Engine result on the same page.
    #
    # This route deliberately performs no database INSERT.
    return render_template(
        "check_vaccination.html",
        profile=profile,
        vaccination_options=vaccination_options,
        form=form_data,
        decision=decision,
    )


@app.route(
    "/profiles/<int:profile_id>/vaccinations/record",
    methods=["GET", "POST"],
)
@login_required
def record_vaccination(profile_id):
    """Validate and record one vaccination for an authorized profile."""

    # Confirm that the selected profile belongs to the logged-in account.
    profile = get_authorized_vaccination_profile(profile_id)

    if profile is None:
        return redirect("/account")

    # Reuse the same controlled vaccine/dose options as Check a vaccination.
    vaccination_options = get_profile_vaccination_options(
        profile["clinical_profile_id"]
    )

    # Use the server date as the only permitted administration date.
    today = date.today()
    today_text = today.isoformat()

    # Display the controlled empty form for a GET request.
    if request.method == "GET":
        return render_template(
            "record_vaccination.html",
            profile=profile,
            vaccination_options=vaccination_options,
            today=today_text,
            form={},
        )

    # -------------------------------------------------------------
    # PROCESS THE POST REQUEST
    # -------------------------------------------------------------

    # Read the submitted values.
    vaccine_value = request.form.get("vaccine_id", "")
    dose_label = request.form.get("dose_label", "").strip()
    date_administered = request.form.get(
        "date_administered",
        "",
    )
    notes = request.form.get("notes", "").strip()

    # Preserve the non-sensitive values if validation fails.
    form_data = dict(request.form)

    error = None
    vaccine_id = None

    # Convert the vaccine ID into an integer.
    #
    # A visitor could alter the HTML manually, so Python must not trust
    # that the browser submitted a valid ID.
    try:
        vaccine_id = int(vaccine_value)
    except (TypeError, ValueError):
        error = "Please select a valid vaccine."

    # Require a dose value.
    if error is None and not dose_label:
        error = "Please select a valid dose."

    # Require the submitted date to be exactly today's server date.
    #
    # This is checked even though the HTML field is read-only.
    if error is None and date_administered != today_text:
        error = (
            "The administration date must be today's date and "
            "cannot be changed."
        )

    # -------------------------------------------------------------
    # CALL THE DECISION ENGINE
    # -------------------------------------------------------------

    if error is None:
        decision = validate_vaccination(
            db,
            profile,
            vaccine_id,
            dose_label,
            today,
        )

        # The engine supplies the understandable clinical error.
        if not decision["valid"]:
            error = decision["message"]

    # Prevent an identical vaccination from being recorded twice
    # for the same profile on the same day.
    #
    # This does not prevent the same vaccine and dose from being
    # recorded again on a different date.
    if error is None:
        duplicate_records = db.execute(
            """
            SELECT id
            FROM vaccination_records
            WHERE profile_id = ?
              AND vaccine_id = ?
              AND dose_label = ?
              AND date_administered = ?
            LIMIT 1
            """,
            profile_id,
            vaccine_id,
            dose_label,
            today_text,
        )

        if duplicate_records:
            error = (
                "This vaccination and dose have already been "
                "recorded for this profile today."
            )

    # Return the form without writing anything when validation fails.
    if error:
        return render_template(
            "record_vaccination.html",
            profile=profile,
            vaccination_options=vaccination_options,
            today=today_text,
            form=form_data,
            error=error,
        )

    # -------------------------------------------------------------
    # INSERT ONE VALID VACCINATION
    # -------------------------------------------------------------

    # Store NULL instead of an empty string when no notes were provided.
    stored_notes = notes if notes else None

    # This INSERT is reached only after:
    #
    # 1. authentication;
    # 2. profile ownership;
    # 3. server-side form validation;
    # 4. a VALID Decision Engine result.
    record_id = db.execute(
        """
        INSERT INTO vaccination_records (
            profile_id,
            vaccine_id,
            dose_label,
            date_administered,
            notes
        )
        VALUES (?, ?, ?, ?, ?)
        """,
        profile_id,
        vaccine_id,
        dose_label,
        today_text,
        stored_notes,
    )

    # Redirect after the INSERT so refreshing the confirmation page
    # does not submit the same vaccination a second time.
    return redirect(
        f"/profiles/{profile_id}/vaccinations/"
        f"{record_id}/confirmation"
    )

def build_profile_calendar(profile, reference_date, recorded_history):
    """
    Build the shared personalized vaccination calendar.

    Architectural and AI assistance disclosure:
    Pelayo de Merlo defined that the complete calendar must always remain
    visible and that every vaccine and dose must be classified by reusing
    the same previously approved Decision Engine used by Check a vaccination
    and Record a vaccination.

    This avoids creating a second set of rules and keeps
    validate_vaccination() as the single source of truth.

    Pelayo also defined the three user-facing results:
    Recorded, May apply now and Does not currently apply.

    OpenAI Codex helped translate those product and architectural decisions
    into the Flask presentation logic below. Pelayo reviewed, understood and
    manually incorporated the code.

    This function reads the existing database rules. It does not modify the
    Decision Engine, the database structure or any vaccination record.
    """

    # SQLite stores dates as YYYY-MM-DD text.
    # Convert that text into a Python date when necessary.
    if isinstance(reference_date, str):
        year, month, day = map(int, reference_date.split("-"))
        reference_date = date(year, month, day)

    # Calculate the profile's age in complete calendar months.
    birth_year, birth_month, birth_day = map(
        int,
        profile["date_of_birth"].split("-"),
    )

    profile_age_months = (
        (reference_date.year - birth_year) * 12
        + reference_date.month
        - birth_month
    )

    if reference_date.day < birth_day:
        profile_age_months -= 1

    # Create a set containing every vaccine-and-dose combination
    # explicitly stored for this profile.
    #
    # A set makes it easy to check whether a calendar row is recorded.
    recorded_keys = {
        (record["vaccine_id"], record["dose_label"])
        for record in recorded_history
    }

    # Detect whether the user has explicitly recorded one of the two
    # alternative rotavirus products.
    selected_rotavirus_product = None

    for record in recorded_history:
        if record["short_name"] in ["Rotarix", "RotaTeq"]:
            selected_rotavirus_product = record["short_name"]
            break

    # Load every recommendation rule for this clinical profile.
    #
    # We do not remove rules according to age, season, sexual risk or CD4.
    # All calendar rows remain visible and are classified afterwards.
    complete_calendar = db.execute(
        """
        SELECT
            recommendation_rules.id AS rule_id,
            recommendation_rules.vaccine_id,
            vaccines.short_name,
            vaccines.vaccine_name,
            recommendation_rules.dose_label,
            recommendation_rules.minimum_age_months,
            recommendation_rules.maximum_age_months,
            recommendation_rules.maximum_age_weeks,
            recommendation_rules.minimum_interval_days,
            recommendation_rules.seasonal,
            recommendation_rules.season_start_month,
            recommendation_rules.season_end_month,
            recommendation_rules.requires_sexual_risk,
            recommendation_rules.requires_low_cd4
        FROM recommendation_rules
        JOIN vaccines
            ON recommendation_rules.vaccine_id = vaccines.id
        WHERE recommendation_rules.clinical_profile_id = ?
        ORDER BY
            COALESCE(recommendation_rules.minimum_age_months, 0),
            recommendation_rules.id
        """,
        profile["clinical_profile_id"],
    )

    # Month names make seasonal conditions easier to understand.
    month_names = {
        1: "January",
        2: "February",
        3: "March",
        4: "April",
        5: "May",
        6: "June",
        7: "July",
        8: "August",
        9: "September",
        10: "October",
        11: "November",
        12: "December",
    }

    # The Decision Engine uses technical messages originally written
    # for vaccination registration.
    #
    # The calendar preserves the same engine result but presents its
    # explanation using informational calendar language.
    calendar_reason_messages = {
        "NO_APPLICABLE_RULE": (
            "The VaxLife Decision Engine did not find a complete recommendation "
            "rule for this vaccine and dose in the selected clinical profile."
        ),
        "INVALID_PROFILE_DATE_OF_BIRTH": (
            "The profile's date of birth could not be used to calculate "
            "the age condition."
        ),
        "MINIMUM_AGE_NOT_REACHED": (
            "The minimum age required by the applicable vaccination rule "
            "has not yet been reached."
        ),
        "INCOMPLETE_SEASONAL_RULE": (
            "The seasonal rule does not contain all the information "
            "required for the VaxLife Decision Engine to evaluate it."
        ),
        "OUTSIDE_SEASONAL_WINDOW": (
            "This vaccination is outside its defined seasonal period "
            "on the current reference date."
        ),
        "SEXUAL_RISK_REQUIREMENT_NOT_MET": (
            "This rule requires the sexual-risk condition, which is not "
            "present in this profile."
        ),
        "LOW_CD4_REQUIREMENT_NOT_MET": (
            "This rule requires the low-CD4 condition, which is not "
            "present in this profile."
        ),
    }

    # Prepare every recommendation rule for the HTML table.
    for rule in complete_calendar:
        rule_key = (rule["vaccine_id"], rule["dose_label"])

        # Store the conditions that will appear underneath the vaccine.
        rule["display_notes"] = []

        minimum_age = rule["minimum_age_months"]
        maximum_age = rule["maximum_age_months"]
        maximum_weeks = rule["maximum_age_weeks"]

        # Explain the minimum age.
        if minimum_age is None:
            minimum_age_text = "No minimum age specified"

        elif minimum_age == 0:
            minimum_age_text = "From birth"

        elif minimum_age % 12 == 0:
            minimum_years = minimum_age // 12
            year_word = "year" if minimum_years == 1 else "years"

            minimum_age_text = (
                f"Minimum age: {minimum_years} {year_word}"
            )

        else:
            minimum_age_text = (
                f"Minimum age: {minimum_age} months"
            )

        rule["display_notes"].append(minimum_age_text)

        # Explain a maximum age when the rule contains one.
        if maximum_age is not None:
            maximum_years = maximum_age // 12
            remaining_months = maximum_age % 12

            if remaining_months == 0:
                maximum_age_text = (
                    f"Maximum age: {maximum_years} years"
                )
            else:
                maximum_age_text = (
                    f"Maximum age: {maximum_years} years "
                    f"{remaining_months} months"
                )

            rule["display_notes"].append(maximum_age_text)

        elif maximum_weeks is not None:
            rule["display_notes"].append(
                f"Maximum age: {maximum_weeks} weeks"
            )

        # Explain the seasonal condition.
        if rule["seasonal"] == 1:
            start_month = month_names.get(
                rule["season_start_month"],
                str(rule["season_start_month"]),
            )

            end_month = month_names.get(
                rule["season_end_month"],
                str(rule["season_end_month"]),
            )

            rule["display_notes"].append(
                f"Seasonal: {start_month}–{end_month}"
            )

        # Explain the structured clinical conditions.
        if rule["requires_sexual_risk"] == 1:
            rule["display_notes"].append(
                "Requires the sexual-risk condition"
            )

        if rule["requires_low_cd4"] == 1:
            rule["display_notes"].append(
                "Requires the low-CD4 condition"
            )

        # Explain the two alternative rotavirus schedules.
        if rule["short_name"] == "Rotarix":
            if selected_rotavirus_product == "Rotarix":
                rule["display_notes"].append(
                    "Selected 2-dose rotavirus schedule"
                )

            elif selected_rotavirus_product == "RotaTeq":
                rule["display_notes"].append(
                    "Alternative 2-dose schedule — RotaTeq is recorded"
                )

            else:
                rule["display_notes"].append(
                    "Alternative 2-dose schedule; use Rotarix or "
                    "RotaTeq, not both"
                )

        elif rule["short_name"] == "RotaTeq":
            if selected_rotavirus_product == "RotaTeq":
                rule["display_notes"].append(
                    "Selected 3-dose rotavirus schedule"
                )

            elif selected_rotavirus_product == "Rotarix":
                rule["display_notes"].append(
                    "Alternative 3-dose schedule — Rotarix is recorded"
                )

            else:
                rule["display_notes"].append(
                    "Alternative 3-dose schedule; use RotaTeq or "
                    "Rotarix, not both"
                )

        # Keep the minimum interval underneath the dose.
        if rule["minimum_interval_days"] is not None:
            rule["interval_text"] = (
                f"Minimum interval: "
                f"{rule['minimum_interval_days']} days"
            )
        else:
            rule["interval_text"] = None

        # -------------------------------------------------------------
        # CALENDAR CLASSIFICATION
        # -------------------------------------------------------------

        # A real stored record always takes priority.
        if rule_key in recorded_keys:
            rule["display_status"] = "Recorded"
            rule["status_class"] = "recorded"
            rule["status_explanation"] = (
                "This vaccine and dose are explicitly recorded in VaxLife."
            )

        else:
            # Pelayo proposed reusing the same approved Decision Engine
            # for every unrecorded calendar row.
            #
            # This is the same function used by Check a vaccination and
            # Record a vaccination. No parallel decision logic is created.
            decision = validate_vaccination(
                db,
                profile,
                rule["vaccine_id"],
                rule["dose_label"],
                reference_date,
            )

            # A valid result becomes a green candidate.
            if decision["valid"]:
                rule["display_status"] = "May apply now"
                rule["status_class"] = "may-apply"
                rule["status_explanation"] = (
                    "The VaxLife Decision Engine found an applicable recommendation "
                    "rule for the circumstances stored in this profile."
                )

            # An invalid result remains visible and explains why.
            else:
                rule["display_status"] = (
                    "Does not currently apply"
                )
                rule["status_class"] = "not-applicable"

                rule["status_explanation"] = (
                    calendar_reason_messages.get(
                        decision["reason"],
                        decision["message"],
                    )
                )

    complete_calendar = prepare_calendar_presentation(
        complete_calendar
    )

    # Convert the calculated age into readable years and months.
    age_years = profile_age_months // 12
    remaining_months = profile_age_months % 12

    if age_years == 0:
        month_word = "month" if remaining_months == 1 else "months"
        profile_age_text = (
            f"{remaining_months} {month_word}"
        )

    elif remaining_months == 0:
        year_word = "year" if age_years == 1 else "years"
        profile_age_text = f"{age_years} {year_word}"

    else:
        year_word = "year" if age_years == 1 else "years"
        month_word = "month" if remaining_months == 1 else "months"

        profile_age_text = (
            f"{age_years} {year_word} "
            f"{remaining_months} {month_word}"
        )

    # Convert structured profile values into readable text.
    if profile["sexual_risk"] == 1:
        sexual_risk_text = "Yes"
    else:
        sexual_risk_text = "No"

    # CD4 information applies only to the HIV clinical profile.
    cd4_text = None

    if profile["profile_category"] == "Adult Living with HIV":
        if profile["low_cd4"] == 1:
            cd4_text = "CD4 < 200 cells/µL"
        else:
            cd4_text = "CD4 ≥ 200 cells/µL"

    reference_date_text = reference_date.strftime("%d %B %Y")

    # Keep assumed_history as an empty compatibility value while the
    # existing Flask routes are reused. No assumed history is calculated.
    return {
        "profile_age_months": profile_age_months,
        "profile_age_text": profile_age_text,
        "sexual_risk_text": sexual_risk_text,
        "cd4_text": cd4_text,
        "reference_date_text": reference_date_text,
        "assumed_history": [],
        "complete_calendar": complete_calendar,
        "selected_rotavirus_product": selected_rotavirus_product,
    }

@app.route(
    "/profiles/<int:profile_id>/vaccinations/<int:record_id>/confirmation"
)
@login_required
def vaccination_confirmation(profile_id, record_id):
    """
    Show the vaccination recorded, the personalised calendar and reminders.

    AI assistance disclosure:
    OpenAI Codex helped structure the reminder retrieval and presentation
    data. Pelayo defined the reminder behaviour, required reuse of the
    existing Decision Engine and chose to preserve the existing database.
    Pelayo reviewed, understood and manually incorporated the code.
    """

    # Confirm that the profile belongs to the authenticated account.
    profile = get_authorized_vaccination_profile(profile_id)

    if profile is None:
        return redirect("/account")

    # Retrieve the vaccination represented by the confirmation URL.
    vaccination_rows = db.execute(
        """
        SELECT
            vaccination_records.id,
            vaccination_records.vaccine_id,
            vaccination_records.dose_label,
            vaccination_records.date_administered,
            vaccination_records.notes,
            vaccines.vaccine_name,
            vaccines.short_name
        FROM vaccination_records
        JOIN vaccines
            ON vaccination_records.vaccine_id = vaccines.id
        JOIN profiles
            ON vaccination_records.profile_id = profiles.id
        WHERE vaccination_records.id = ?
          AND vaccination_records.profile_id = ?
          AND profiles.account_id = ?
        """,
        record_id,
        profile_id,
        session["account_id"],
    )

    # Return safely if the record does not exist or belongs elsewhere.
    if not vaccination_rows:
        return redirect(
            url_for(
                "personal_vaccination_record",
                profile_id=profile_id,
            )
        )

    vaccination = vaccination_rows[0]

    # Retrieve every real vaccination stored for this profile.
    recorded_history = db.execute(
        """
        SELECT
            vaccination_records.id,
            vaccination_records.vaccine_id,
            vaccines.vaccine_name,
            vaccines.short_name,
            vaccination_records.dose_label,
            vaccination_records.date_administered,
            vaccination_records.notes
        FROM vaccination_records
        JOIN vaccines
            ON vaccination_records.vaccine_id = vaccines.id
        WHERE vaccination_records.profile_id = ?
        ORDER BY
            vaccination_records.date_administered,
            vaccination_records.id
        """,
        profile_id,
    )

    # Reuse the shared calendar function proposed by Pelayo.
    calendar_context = build_profile_calendar(
        profile,
        vaccination["date_administered"],
        recorded_history,
    )

    # Read the login email associated with the authenticated account.
    account_rows = db.execute(
        """
        SELECT email
        FROM accounts
        WHERE id = ?
        """,
        session["account_id"],
    )

    account_email = account_rows[0]["email"]

    # Retrieve reminders already saved for this profile.
    reminder_rows = db.execute(
        """
        SELECT
            reminders.id,
            reminders.vaccine_id,
            reminders.reminder_date,
            reminders.sent,
            vaccines.short_name,
            vaccines.vaccine_name
        FROM reminders
        JOIN vaccines
            ON reminders.vaccine_id = vaccines.id
        WHERE reminders.profile_id = ?
        ORDER BY reminders.id
        """,
        profile_id,
    )

    # Create a dictionary so Python can find a reminder by vaccine ID.
    #
    # The existing reminders table stores a vaccine, not a dose.
    # Therefore, one profile has one active reminder per vaccine.
    reminders_by_vaccine = {}

    for reminder in reminder_rows:
        reminder_date = date.fromisoformat(
            reminder["reminder_date"]
        )

        reminder["reminder_date_text"] = (
            reminder_date.strftime("%d %B %Y")
        )

        reminder["date_reached"] = reminder_date <= date.today()

        reminders_by_vaccine[reminder["vaccine_id"]] = reminder

    # Attach reminder information to the corresponding calendar rows.
    #
    # If a vaccine has several doses that currently apply, display only
    # one reminder control because the database stores vaccine-level
    # reminders rather than dose-level reminders.
    vaccines_with_reminder_control = set()

    for rule in calendar_context["complete_calendar"]:
        vaccine_id = rule["vaccine_id"]

        rule["reminder"] = reminders_by_vaccine.get(vaccine_id)
        rule["show_reminder_action"] = False

        if (
            rule["display_status"] == "May apply now"
            and vaccine_id not in vaccines_with_reminder_control
        ):
            rule["show_reminder_action"] = True
            vaccines_with_reminder_control.add(vaccine_id)

    # Read any result returned after attempting to save a reminder.
    reminder_status = request.args.get("reminder_status")
    reminder_feedback = None

    if reminder_status == "saved":
        reminder_feedback = {
            "success": True,
            "title": "Reminder saved",
            "message": (
                "Your reminder for "
                + request.args.get(
                    "vaccine_name",
                    "this vaccination",
                )
                + " has been saved for "
                + request.args.get("reminder_date", "")
                + "."
            ),
        }

    elif reminder_status == "missing-date":
        reminder_feedback = {
            "success": False,
            "title": "Reminder not saved",
            "message": "Please select a reminder date.",
        }

    elif reminder_status == "invalid-date":
        reminder_feedback = {
            "success": False,
            "title": "Reminder not saved",
            "message": "Please select a valid reminder date.",
        }

    elif reminder_status == "not-future":
        reminder_feedback = {
            "success": False,
            "title": "Reminder not saved",
            "message": "Please select a future reminder date.",
        }

    elif reminder_status == "not-applicable":
        engine_message = request.args.get("engine_message", "")

        reminder_feedback = {
            "success": False,
            "title": "Reminder not saved",
            "message": (
                "This reminder could not be saved because the "
                "vaccination does not currently apply to this profile. "
                + engine_message
            ),
        }

    # Send the vaccination, calendar and reminders to Jinja.
    return render_template(
        "vaccination_confirmation.html",
        profile=profile,
        vaccination=vaccination,
        recorded_history=recorded_history,
        complete_calendar=calendar_context["complete_calendar"],
        selected_rotavirus_product=calendar_context[
            "selected_rotavirus_product"
        ],
        calendar_context=calendar_context,
        account_email=account_email,
        reminder_feedback=reminder_feedback,
    )


@app.route(
    "/profiles/<int:profile_id>/vaccination-calendar/reminders",
    defaults={"record_id": None},
    methods=["POST"],
)
@app.route(
    "/profiles/<int:profile_id>/vaccinations/"
    "<int:record_id>/reminders",
    methods=["POST"],
)
@login_required
def save_vaccination_reminder(profile_id, record_id):
    """
    Save or update one vaccine-level reminder.

    A reminder can be created from the profile vaccination calendar or
    from the confirmation page shown after recording a vaccination.

    Reminders are offered only when the Decision Engine determines that
    the vaccination may currently apply. They are stored in VaxLife for
    later consultation and do not generate emails or notifications.
    """

    # Confirm ownership of the profile.
    profile = get_authorized_vaccination_profile(profile_id)

    if profile is None:
        return redirect("/account")

    # When the request comes from a vaccination confirmation page,
    # confirm that its record belongs to this profile and account.
    if record_id is not None:
        record_rows = db.execute(
            """
            SELECT vaccination_records.id
            FROM vaccination_records
            JOIN profiles
                ON vaccination_records.profile_id = profiles.id
            WHERE vaccination_records.id = ?
              AND vaccination_records.profile_id = ?
              AND profiles.account_id = ?
            """,
            record_id,
            profile_id,
            session["account_id"],
        )

        if not record_rows:
            return redirect(
                url_for(
                    "personal_vaccination_record",
                    profile_id=profile_id,
                )
            )

    def redirect_after_reminder(reminder_status, **extra_values):
        """
        Return to the page from which the reminder was submitted.
        """

        if record_id is None:
            endpoint = "profile_vaccination_calendar_placeholder"
            destination_values = {
                "profile_id": profile_id,
            }

        else:
            endpoint = "vaccination_confirmation"
            destination_values = {
                "profile_id": profile_id,
                "record_id": record_id,
            }

        return redirect(
            url_for(
                endpoint,
                **destination_values,
                reminder_status=reminder_status,
                **extra_values,
            )
        )

    # Read the controlled values submitted by the calendar row.
    vaccine_id_text = request.form.get("vaccine_id", "").strip()
    dose_label = request.form.get("dose_label", "").strip()
    reminder_date_text = request.form.get(
        "reminder_date",
        "",
    ).strip()

    # A date is required.
    if not reminder_date_text:
        return redirect_after_reminder("missing-date")

    # Convert the HTML date into a Python date.
    try:
        reminder_date = date.fromisoformat(reminder_date_text)

    except ValueError:
        return redirect_after_reminder("invalid-date")

    # A reminder must be set for a future date.
    if reminder_date <= date.today():
        return redirect_after_reminder("not-future")

    # Convert and validate the controlled vaccine ID.
    try:
        vaccine_id = int(vaccine_id_text)

    except ValueError:
        return redirect_after_reminder(
            "not-applicable",
            engine_message=(
                "The selected vaccine could not be identified."
            ),
        )

    # Reuse the same Decision Engine used by Check and Record.
    decision = validate_vaccination(
        db,
        profile,
        vaccine_id,
        dose_label,
        date.today(),
    )

    # Do not save a reminder if the vaccination no longer applies.
    if not decision["valid"]:
        return redirect_after_reminder(
            "not-applicable",
            engine_message=decision["message"],
        )

    # Confirm that the vaccine exists and obtain its readable name.
    vaccine_rows = db.execute(
        """
        SELECT
            id,
            vaccine_name,
            short_name
        FROM vaccines
        WHERE id = ?
        """,
        vaccine_id,
    )

    if not vaccine_rows:
        return redirect_after_reminder(
            "not-applicable",
            engine_message=(
                "The selected vaccine could not be identified."
            ),
        )

    vaccine = vaccine_rows[0]

    # A profile has one active reminder per vaccine.
    existing_reminders = db.execute(
        """
        SELECT id
        FROM reminders
        WHERE profile_id = ?
          AND vaccine_id = ?
        ORDER BY id
        """,
        profile_id,
        vaccine_id,
    )

    if existing_reminders:
        # Update the existing reminder instead of creating a duplicate.
        db.execute(
            """
            UPDATE reminders
            SET reminder_date = ?,
                sent = ?
            WHERE id = ?
            """,
            reminder_date.isoformat(),
            0,
            existing_reminders[0]["id"],
        )

    else:
        # Create the first reminder for this vaccine and profile.
        db.execute(
            """
            INSERT INTO reminders (
                profile_id,
                vaccine_id,
                reminder_date,
                sent
            )
            VALUES (?, ?, ?, ?)
            """,
            profile_id,
            vaccine_id,
            reminder_date.isoformat(),
            0,
        )

    # Return to the originating calendar with a success message.
    return redirect_after_reminder(
        "saved",
        vaccine_name=vaccine["short_name"],
        reminder_date=reminder_date.strftime("%d %B %Y"),
    )

@app.route("/profiles/<int:profile_id>/vaccination-history")
@login_required
def vaccination_history_placeholder(profile_id):
    """
    Show every vaccination explicitly recorded for one profile.

    AI assistance disclosure:
    OpenAI Codex helped structure the ownership check, SQL query and
    presentation data for this route. The application owner reviewed,
    understood and manually incorporated the proposed code.

    This route is read-only. It does not calculate assumed history and does
    not execute the Decision Engine.
    """

    # Obtain the profile only if it belongs to the authenticated account.
    profile = get_authorized_vaccination_profile(profile_id)

    if profile is None:
        return redirect("/account")

    # Read every real vaccination record stored for this profile.
    #
    # The JOIN with vaccines allows the page to display both the short name
    # and the complete vaccine name.
    recorded_history = db.execute(
        """
        SELECT
            vaccination_records.id,
            vaccination_records.vaccine_id,
            vaccines.short_name,
            vaccines.vaccine_name,
            vaccination_records.dose_label,
            vaccination_records.date_administered,
            vaccination_records.notes
        FROM vaccination_records
        JOIN vaccines
            ON vaccination_records.vaccine_id = vaccines.id
        WHERE vaccination_records.profile_id = ?
        ORDER BY
            vaccination_records.date_administered DESC,
            vaccination_records.id DESC
        """,
        profile_id,
    )

    # Send the profile and its real records to Jinja.
    return render_template(
        "vaccination_history.html",
        profile=profile,
        recorded_history=recorded_history,
    )


@app.route("/profiles/<int:profile_id>/vaccination-calendar")
@login_required
def profile_vaccination_calendar_placeholder(profile_id):
    """
    Show the complete functional vaccination calendar for one profile.

    The shared build_profile_calendar() function classifies every row
    by reusing the same Decision Engine used by Check and Record.

    Saved reminders are attached only to vaccinations classified as
    May apply now.
    """

    # Verify that the selected profile belongs to the current account.
    profile = get_authorized_vaccination_profile(profile_id)

    if profile is None:
        return redirect("/account")

    # Retrieve every vaccination explicitly recorded for this profile.
    recorded_history = db.execute(
        """
        SELECT
            vaccination_records.id,
            vaccination_records.vaccine_id,
            vaccination_records.dose_label,
            vaccination_records.date_administered,
            vaccination_records.notes,
            vaccines.short_name,
            vaccines.vaccine_name
        FROM vaccination_records
        JOIN vaccines
            ON vaccination_records.vaccine_id = vaccines.id
        WHERE vaccination_records.profile_id = ?
        ORDER BY
            vaccination_records.date_administered,
            vaccination_records.id
        """,
        profile_id,
    )

    # Build the same functional calendar used after recording a vaccine.
    calendar_context = build_profile_calendar(
        profile,
        date.today(),
        recorded_history,
    )

    # Retrieve reminders already stored for this profile.
    reminder_rows = db.execute(
        """
        SELECT
            reminders.id,
            reminders.vaccine_id,
            reminders.reminder_date,
            reminders.sent,
            vaccines.short_name,
            vaccines.vaccine_name
        FROM reminders
        JOIN vaccines
            ON reminders.vaccine_id = vaccines.id
        WHERE reminders.profile_id = ?
        ORDER BY reminders.id
        """,
        profile_id,
    )

    # The current database stores one reminder per vaccine rather than
    # one reminder per individual dose.
    reminders_by_vaccine = {}

    for reminder in reminder_rows:
        reminder_date = date.fromisoformat(
            reminder["reminder_date"]
        )

        reminder["reminder_date_text"] = (
            reminder_date.strftime("%d %B %Y")
        )

        reminder["date_reached"] = (
            reminder_date <= date.today()
        )

        reminders_by_vaccine[
            reminder["vaccine_id"]
        ] = reminder

    # Attach reminders to the calendar.
    #
    # If several doses of the same vaccine may apply, show only one
    # reminder control because reminders are stored at vaccine level.
    vaccines_with_reminder_control = set()

    for rule in calendar_context["complete_calendar"]:
        vaccine_id = rule["vaccine_id"]

        rule["reminder"] = reminders_by_vaccine.get(
            vaccine_id
        )

        rule["show_reminder_action"] = False

        if (
            rule["display_status"] == "May apply now"
            and vaccine_id not in vaccines_with_reminder_control
        ):
            rule["show_reminder_action"] = True
            vaccines_with_reminder_control.add(vaccine_id)

    # Read the result returned after attempting to save a reminder.
    reminder_status = request.args.get("reminder_status")
    reminder_feedback = None

    if reminder_status == "saved":
        reminder_feedback = {
            "success": True,
            "title": "Reminder saved",
            "message": (
                "Your reminder for "
                + request.args.get(
                    "vaccine_name",
                    "this vaccination",
                )
                + " has been saved for "
                + request.args.get("reminder_date", "")
                + "."
            ),
        }

    elif reminder_status == "missing-date":
        reminder_feedback = {
            "success": False,
            "title": "Reminder not saved",
            "message": "Please select a reminder date.",
        }

    elif reminder_status == "invalid-date":
        reminder_feedback = {
            "success": False,
            "title": "Reminder not saved",
            "message": "Please select a valid reminder date.",
        }

    elif reminder_status == "not-future":
        reminder_feedback = {
            "success": False,
            "title": "Reminder not saved",
            "message": "Please select a future reminder date.",
        }

    elif reminder_status == "not-applicable":
        engine_message = request.args.get(
            "engine_message",
            "",
        )

        reminder_feedback = {
            "success": False,
            "title": "Reminder not saved",
            "message": (
                "This reminder could not be saved because the "
                "vaccination does not currently apply to this "
                "profile. "
                + engine_message
            ),
        }

    return render_template(
        "profile_vaccination_calendar.html",
        profile=profile,
        recorded_history=recorded_history,
        complete_calendar=calendar_context[
            "complete_calendar"
        ],
        selected_rotavirus_product=calendar_context[
            "selected_rotavirus_product"
        ],
        calendar_context=calendar_context,
        reminder_feedback=reminder_feedback,
    )

@app.route("/account/delete", methods=["POST"])
@login_required
def delete_account():
    """Delete the account and all health data stored under it."""

    account_id = session["account_id"]
    delete_account_data(account_id)

    session.clear()

    return redirect("/")


@app.route("/logout")
def logout():
    """End the current account session."""

    account_id = session.get("account_id")
    if account_id and session.get("demo_account"):
        delete_account_data(account_id)

    # Remove the authenticated account from the session.
    session.clear()

    # Return the user to the public Home page.
    return redirect("/")
