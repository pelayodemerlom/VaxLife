# =============================================================================
# VAXLIFE DECISION ENGINE — PROJECT AND AI ASSISTANCE DISCLOSURE
# =============================================================================
#
# Pelayo de Merlo defined and supervised the clinical and product behaviour
# implemented by this Decision Engine.
#
# Pelayo made the architectural decision to separate the Decision Engine from
# app.py so that VaxLife's central and differentiating logic would remain
# identifiable, reusable and easier to understand and maintain.
#
# Pelayo also made the final design decision to implement a simplified,
# rule-based and sequential Decision Engine. The engine loads the relevant
# clinical rules from the database and progressively filters them according
# to the conditions agreed for the current CS50 project scope.
#
# OpenAI Codex provided greater implementation assistance in this file because
# translating the agreed clinical rules into Python required techniques beyond
# some of the introductory programming patterns used in CS50. This assistance
# included structuring successive rule filtering, date calculations, seasonal
# checks and consistent validation results.
#
# Pelayo reviewed the proposed logic, requested corrections, manually copied
# the code into GitHub Codespaces and validated its behaviour through tests
# using the three supported clinical profiles.
#
# Clinical recommendation rules remain stored in the frozen SQLite database.
# This Python file executes those rules; it does not redefine them.
# =============================================================================

from datetime import date


def calculate_age_in_months(date_of_birth, current_date):
    """Calculate complete chronological months from a date of birth."""

    # Convert the SQLite ISO date into a Python date.
    birth_date = date.fromisoformat(date_of_birth)

    # First calculate the difference between years and months.
    age_in_months = (
        (current_date.year - birth_date.year) * 12
        + current_date.month
        - birth_date.month
    )

    # Do not count the current month until the day of the month
    # corresponding to the birthday has been reached.
    if current_date.day < birth_date.day:
        age_in_months -= 1

    return age_in_months


def is_month_inside_season(current_month, start_month, end_month):
    """Return True when a month belongs to a seasonal window."""

    # A normal window remains inside one calendar year.
    #
    # Example:
    # March to June means 3 <= current month <= 6.
    if start_month <= end_month:
        return start_month <= current_month <= end_month

    # A window where the starting month is greater than the ending
    # month crosses the end of the calendar year.
    #
    # Example:
    # September to March includes:
    # September, October, November, December, January, February and March.
    return current_month >= start_month or current_month <= end_month


def validation_result(valid, reason=None, message=None):
    """Create one consistent result for Flask to interpret."""

    # Every result uses the same simple structure.
    #
    # app.py will later check the value of "valid":
    #
    # True  -> the vaccination may be inserted.
    # False -> no vaccination may be inserted.
    return {
        "valid": valid,
        "reason": reason,
        "message": message,
    }

# =============================================================================
# PSEUDOCODE — SIMPLIFIED SEQUENTIAL RULE PIPELINE
# =============================================================================
#
# Pelayo selected this simplified rule-based and sequential model for the
# current VaxLife implementation.
#
# Pelayo deliberately reduced the scope of the Engine so that it classifies
# one vaccine and dose at a time without reconstructing complete vaccination
# trajectories.
#
# Think of the process as a series of controlled checks:
#
# 1. Load the database rules matching the selected clinical profile,
#    vaccine and dose.
#
# 2. If no matching rule exists, reject the vaccination.
#
# 3. For Rotarix and RotaTeq only, check whether the alternative rotavirus
#    product has already been recorded. If so, reject the selected product
#    because the two schedules must not be mixed.
#
# 4. Keep only rules that satisfy the minimum-age requirement.
#
# 5. From those rules, keep only rules that satisfy any maximum-age
#    requirement already stored in SQLite.
#
# 6. From the remaining rules, keep only rules valid for the current
#    seasonal window.
#
# 7. From those rules, keep only rules whose sexual-risk requirement
#    matches the profile.
#
# 8. From those rules, keep only rules whose low-CD4 requirement matches
#    the profile.
#
# 9. If one or more complete rule paths remain, accept the vaccination.
#    Otherwise, reject it at the first failed check and explain why.
#
# Flask receives the final result as a dictionary containing:
#     valid   -> True or False
#     reason  -> a stable internal reason code
#     message -> an understandable message for the user
#
# The same function is reused by Check a vaccination, Record a vaccination
# and the complete personalised calendar.
#
# The Engine deliberately does not reconstruct missing vaccination history,
# require previous doses, calculate dose intervals from stored records,
# select the next vaccination or schedule reminders. Those exclusions keep
# the current project scope simple and avoid treating an incomplete VaxLife
# record as a complete clinical history.
# =============================================================================

def validate_vaccination(
    db,
    profile,
    vaccine_id,
    dose_label,
    current_date,
):
    """Validate one vaccination independently using SQLite rules."""

    # -----------------------------------------------------------------
    # 1. CLINICAL PROFILE
    # -----------------------------------------------------------------
    #
    # The engine retrieves the applicable rules itself.
    #
    # app.py does not select a rule and does not pass clinical knowledge
    # into this function.
    #
    # A rule must match:
    # clinical profile + vaccine + dose.
    rules = db.execute(
        """
        SELECT
            recommendation_rules.id,
            recommendation_rules.clinical_profile_id,
            recommendation_rules.vaccine_id,
            recommendation_rules.dose_label,
            recommendation_rules.minimum_age_months,
            recommendation_rules.maximum_age_months,
            recommendation_rules.maximum_age_weeks,
            recommendation_rules.seasonal,
            recommendation_rules.season_start_month,
            recommendation_rules.season_end_month,
            recommendation_rules.requires_sexual_risk,
            recommendation_rules.requires_low_cd4,
            vaccines.short_name
        FROM recommendation_rules
        JOIN vaccines
            ON recommendation_rules.vaccine_id = vaccines.id
        WHERE recommendation_rules.clinical_profile_id = ?
          AND recommendation_rules.vaccine_id = ?
          AND recommendation_rules.dose_label = ?
        """,
        profile["clinical_profile_id"],
        vaccine_id,
        dose_label,
    )

    # If no rule matches the three controlled values, the vaccination
    # is not applicable to this clinical profile.
    if not rules:
        return validation_result(
            False,
            "NO_APPLICABLE_RULE",
            (
                "This vaccine and dose are not applicable to the "
                "selected clinical profile."
            ),
        )
    # Rotarix and RotaTeq are alternative rotavirus schedules.
    #
    # Once one product has been recorded for this profile, the other
    # product must not be used for a later rotavirus vaccination.
    selected_product = rules[0]["short_name"]

    if selected_product in ("Rotarix", "RotaTeq"):
        recorded_rotavirus_products = db.execute(
            """
            SELECT DISTINCT vaccines.short_name
            FROM vaccination_records
            JOIN vaccines
                ON vaccination_records.vaccine_id = vaccines.id
            WHERE vaccination_records.profile_id = ?
              AND vaccines.short_name IN ('Rotarix', 'RotaTeq')
            """,
            profile["id"],
        )

        recorded_product_names = {
            record["short_name"]
            for record in recorded_rotavirus_products
        }

        if selected_product == "Rotarix":
            alternative_product = "RotaTeq"
        else:
            alternative_product = "Rotarix"

        if alternative_product in recorded_product_names:
            return validation_result(
                False,
                "ALTERNATIVE_ROTAVIRUS_PRODUCT_RECORDED",
                (
                    f"This profile has already started the rotavirus "
                    f"schedule with {alternative_product}. "
                    f"{selected_product} is an alternative product and "
                    f"should not be used in the same schedule."
                ),
            )

    # Calculate age once and reuse it for every matching rule.
    try:
        birth_date = date.fromisoformat(profile["date_of_birth"])

        age_in_months = calculate_age_in_months(
            profile["date_of_birth"],
            current_date,
        )

        age_in_days = (current_date - birth_date).days

    except (TypeError, ValueError):
        return validation_result(
            False,
            "INVALID_PROFILE_DATE_OF_BIRTH",
            (
                "The profile does not contain a valid date of birth."
            ),
        )

    # Several database rules may represent alternative eligibility
    # paths for the same vaccine and dose.
    remaining_rules = rules

    # -----------------------------------------------------------------
    # 2. MINIMUM AGE
    # -----------------------------------------------------------------

    minimum_age_eligible_rules = []

    for rule in remaining_rules:
        minimum_age = rule["minimum_age_months"]

        if minimum_age is None or age_in_months >= minimum_age:
            minimum_age_eligible_rules.append(rule)

    if not minimum_age_eligible_rules:
        return validation_result(
            False,
            "MINIMUM_AGE_NOT_REACHED",
            (
                "This vaccination cannot be recorded yet because "
                "the minimum age has not been reached."
            ),
        )

    remaining_rules = minimum_age_eligible_rules

    # -----------------------------------------------------------------
    # 3. MAXIMUM AGE
    # -----------------------------------------------------------------

    maximum_age_eligible_rules = []

    for rule in remaining_rules:
        maximum_age_months = rule["maximum_age_months"]
        maximum_age_weeks = rule["maximum_age_weeks"]

        within_maximum_age = True

        if (
            maximum_age_months is not None
            and age_in_months > maximum_age_months
        ):
            within_maximum_age = False

        if (
            maximum_age_weeks is not None
            and age_in_days > maximum_age_weeks * 7
        ):
            within_maximum_age = False

        if within_maximum_age:
            maximum_age_eligible_rules.append(rule)

    if not maximum_age_eligible_rules:
        return validation_result(
            False,
            "MAXIMUM_AGE_EXCEEDED",
            (
                "This vaccination does not currently apply because "
                "the maximum age for this vaccine and dose has passed."
            ),
        )

    remaining_rules = maximum_age_eligible_rules

    # -----------------------------------------------------------------
    # 4. SEASON
    # -----------------------------------------------------------------

    season_eligible_rules = []
    season_configuration_error = False

    for rule in remaining_rules:

        # Non-seasonal rules do not need a seasonal check.
        if rule["seasonal"] != 1:
            season_eligible_rules.append(rule)
            continue

        start_month = rule["season_start_month"]
        end_month = rule["season_end_month"]

        # A seasonal rule requires both limits in the database.
        if start_month is None or end_month is None:
            season_configuration_error = True
            continue

        if is_month_inside_season(
            current_date.month,
            start_month,
            end_month,
        ):
            season_eligible_rules.append(rule)

    if not season_eligible_rules:

        # Distinguish a missing database configuration from an ordinary
        # vaccination outside its seasonal window.
        if season_configuration_error:
            return validation_result(
                False,
                "INCOMPLETE_SEASONAL_RULE",
                (
                    "This vaccination cannot be validated because its "
                    "seasonal rule is incomplete."
                ),
            )

        return validation_result(
            False,
            "OUTSIDE_SEASONAL_WINDOW",
            (
                "This seasonal vaccination cannot be recorded at "
                "this time of year."
            ),
        )

    remaining_rules = season_eligible_rules

    # -----------------------------------------------------------------
    # 5. SEXUAL RISK
    # -----------------------------------------------------------------

    sexual_risk_eligible_rules = []

    for rule in remaining_rules:

        # The rule requires this condition only when SQLite stores 1.
        #
        # NULL means that sexual risk is not relevant to that rule.
        if (
            rule["requires_sexual_risk"] != 1
            or profile["sexual_risk"] == 1
        ):
            sexual_risk_eligible_rules.append(rule)

    if not sexual_risk_eligible_rules:
        return validation_result(
            False,
            "SEXUAL_RISK_REQUIREMENT_NOT_MET",
            (
                "This vaccination requires a sexual-risk condition "
                "that is not present in the selected profile."
            ),
        )

    remaining_rules = sexual_risk_eligible_rules

    # -----------------------------------------------------------------
    # 6. LOW CD4
    # -----------------------------------------------------------------

    low_cd4_eligible_rules = []

    for rule in remaining_rules:

        # The rule requires low CD4 only when SQLite stores 1.
        #
        # NULL means that CD4 status is not relevant to that rule.
        if (
            rule["requires_low_cd4"] != 1
            or profile["low_cd4"] == 1
        ):
            low_cd4_eligible_rules.append(rule)

    if not low_cd4_eligible_rules:
        return validation_result(
            False,
            "LOW_CD4_REQUIREMENT_NOT_MET",
            (
                "This vaccination requires the low-CD4 condition "
                "defined in the selected profile."
            ),
        )

    # At least one database rule has passed every applicable condition.
    return validation_result(
        True,
        "VALID",
        "The vaccination satisfies the applicable recommendation rule.",
    )
