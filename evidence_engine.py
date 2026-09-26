# =============================================================================
# VAXLIFE EVIDENCE ENGINE
# =============================================================================
#
# During the initial implementation discussion, Codex proposed placing the
# evidence-retrieval function directly in app.py.
#
# Pelayo chose instead to preserve VaxLife's layered architecture by creating
# a separate evidence_engine.py module.
#
# VaxLife therefore has three independent Python layers:
#
#     app.py
#         Web routes, authentication, forms and presentation orchestration.
#
#     decision_engine.py
#         Determines whether a vaccination may apply.
#
#     evidence_engine.py
#         Constructs the complete Evidence Fingerprint for a vaccine.
#
# Pelayo also chose to store the personally curated editorial evidence as
# structured SQL data instead of embedding static text in HTML templates or
# hard-coding it in Python.
#
# Organising the evidence into database categories, clinical contexts,
# sources and ordered records required substantially more initial work.
# However, this decision made it possible to build a reusable Evidence Engine
# rather than a collection of static information pages.
#
#     SQL
#         Stores the curated knowledge.
#
#     Evidence Engine
#         Resolves specificity, inheritance, components and intentional reuse.
#
#     HTML and CSS
#         Present the resolved evidence visually.
#
# The Decision Engine and Evidence Engine are the two central domain
# components of VaxLife. They remain independent and contain no Flask,
# session, route or template logic.
# =============================================================================


# Define the approved Evidence Fingerprint order and its public labels.
EVIDENCE_CATEGORIES = (
    (
        "VACCINE_OVERVIEW",
        "Vaccine overview",
    ),
    (
        "CURRENT_DISEASE_BURDEN",
        "Current disease burden",
    ),
    (
        "DISEASE_SEVERITY",
        "Disease severity",
    ),
    (
        "PROTECTION_FROM_VACCINATION",
        "Protection from vaccination",
    ),
    (
        "PROTECTION_DURABILITY",
        "Protection durability",
    ),
    (
        "POPULATION_IMPACT",
        "Population impact",
    ),
    (
        "WHAT_REMAINS_AFTER_VACCINATION",
        "What remains after vaccination",
    ),
    (
        "COMMON_REACTIONS_OF_THE_VACCINATION",
        "Common reactions",
    ),
    (
        "SERIOUS_ADVERSE_EVENTS_OF_THE_VACCINATION",
        "Serious adverse events",
    ),
    (
        "COMPONENT_SPECIFIC_ADVERSE_EVENT",
        "Component-specific adverse event",
    ),
)


# Map each formulation to the disease-level evidence that it may use.
#
# These relationships remain evidence relationships. They must never be used
# to infer membership in a clinical recommendation profile.
VACCINE_DISEASE_EVIDENCE = {
    "Hexavalent": (
        "Diphtheria",
        "Tetanus",
        "Pertussis",
        "HepB",
        "Polio",
        "Hib",
    ),
    "DTPa-IPV": (
        "Diphtheria",
        "Tetanus",
        "Pertussis",
        "Polio",
    ),
    "HepB": ("HepB",),
    "Rotarix": ("Rotavirus",),
    "RotaTeq": ("Rotavirus",),
    "MenB": ("MenB disease",),
    "MenACWY": ("MenACWY disease",),
    "MMR": (
        "Measles",
        "Mumps",
        "Rubella",
    ),
    "VAR": ("Varicella",),
    "HPV": ("HPV",),
    "Flu": ("Influenza",),
    "RSV": ("RSV",),
    "RSV Vaccine": ("RSV",),
    "HZ": ("Herpes zoster",),
    "COVID-19": ("COVID-19",),
    "Mpox": ("Mpox",),
    "HepA": ("Hepatitis A",),
}


# Define audited vaccine-level reuse.
#
# MenC deliberately reuses the established general MenACWY evidence instead
# of storing a duplicated vaccine-specific fingerprint.
VACCINE_EVIDENCE_REUSE = {}

VACCINE_CATEGORY_EVIDENCE_REUSE = {
    "MenC": {
        "MenACWY": (
            "POPULATION_IMPACT",
        ),
    },
}

# Component-specific adverse events must only be included for their approved
# formulation context. They must not spread to every vaccine containing the
# same disease or antigen.
COMPONENT_CONTEXTS = {
    "Hexavalent": ("Hexavalent / Hexyon",),
    "DTPa-IPV": ("DTPa-IPV / Boostrix Polio",),
}


def _add_unique_records(destination, records, seen_ids):
    """Append evidence records once, preserving their original dictionaries."""

    for record in records:
        record_id = record["id"]

        if record_id not in seen_ids:
            destination.append(record)
            seen_ids.add(record_id)


def _get_vaccine(db, vaccine_id):
    """Return one vaccine or None when the identifier does not exist."""

    vaccines = db.execute(
        """
        SELECT id, short_name, vaccine_name
        FROM vaccines
        WHERE id = ?
        """,
        vaccine_id,
    )

    if len(vaccines) != 1:
        return None

    return vaccines[0]


def _get_coverage(db, vaccine_id):
    """Return the ordered protection targets stored for one formulation."""

    return db.execute(
        """
        SELECT coverage_target
        FROM vaccine_coverage
        WHERE vaccine_id = ?
        ORDER BY id
        """,
        vaccine_id,
    )


def _get_vaccine_level_records(db, vaccine_id):
    """Return general and profile-specific evidence stored for one vaccine."""

    return db.execute(
        """
        SELECT
            vaccine_evidence.*,
            vaccines.short_name AS evidence_vaccine,
            NULL AS evidence_disease
        FROM vaccine_evidence
        JOIN vaccines
            ON vaccine_evidence.vaccine_id = vaccines.id
        WHERE vaccine_evidence.vaccine_id = ?
        ORDER BY
            vaccine_evidence.display_order,
            vaccine_evidence.id
        """,
        vaccine_id,
    )


def _get_disease_level_records(db, disease_short_name):
    """Return reusable evidence stored at disease level."""

    return db.execute(
        """
        SELECT
            vaccine_evidence.*,
            NULL AS evidence_vaccine,
            diseases.short_name AS evidence_disease
        FROM vaccine_evidence
        JOIN diseases
            ON vaccine_evidence.disease_id = diseases.id
        WHERE diseases.short_name = ?
          AND vaccine_evidence.category !=
              'COMPONENT_SPECIFIC_ADVERSE_EVENT'
        ORDER BY
            vaccine_evidence.display_order,
            vaccine_evidence.id
        """,
        disease_short_name,
    )


def _get_component_records(db, vaccine_context):
    """Return adverse-event evidence restricted to one formulation context."""

    return db.execute(
        """
        SELECT
            vaccine_evidence.*,
            NULL AS evidence_vaccine,
            diseases.short_name AS evidence_disease
        FROM vaccine_evidence
        JOIN diseases
            ON vaccine_evidence.disease_id = diseases.id
        WHERE vaccine_evidence.category =
              'COMPONENT_SPECIFIC_ADVERSE_EVENT'
          AND vaccine_evidence.vaccine_context = ?
        ORDER BY
            vaccine_evidence.display_order,
            vaccine_evidence.id
        """,
        vaccine_context,
    )


def _resolve_category(records, category, clinical_profile_id):
    """
    Resolve one Evidence Fingerprint category.

    Profile-specific evidence replaces general evidence for the same category.
    General and profile-specific versions must never be displayed together.
    """

    category_records = [
        record
        for record in records
        if record["category"] == category
    ]

    if clinical_profile_id is not None:
        specific_records = [
            record
            for record in category_records
            if record["clinical_profile_id"] == clinical_profile_id
        ]

        if specific_records:
            return specific_records

    return [
        record
        for record in category_records
        if record["clinical_profile_id"] is None
    ]


def get_vaccine_evidence(
    db,
    vaccine_id,
    clinical_profile_id=None,
):
    """
    Construct the complete ordered Evidence Fingerprint for one vaccine.

    Evidence is assembled from:

    1. evidence stored directly for the selected vaccine;
    2. approved vaccine-level reuse;
    3. reusable disease-level evidence;
    4. formulation-specific component evidence;
    5. profile-specific evidence when a profile context is available.

    The function does not determine whether the vaccine is recommended.
    """

    vaccine = _get_vaccine(db, vaccine_id)

    if vaccine is None:
        return None

    all_records = []
    seen_ids = set()

    # -------------------------------------------------------------
    # 1. DIRECT VACCINE EVIDENCE
    # -------------------------------------------------------------

    direct_records = _get_vaccine_level_records(
        db,
        vaccine["id"],
    )

    _add_unique_records(
        all_records,
        direct_records,
        seen_ids,
    )

    # -------------------------------------------------------------
    # 2. INTENTIONAL VACCINE-LEVEL REUSE
    # -------------------------------------------------------------

    reused_vaccine_names = VACCINE_EVIDENCE_REUSE.get(
        vaccine["short_name"],
        (),
    )

    for reused_vaccine_name in reused_vaccine_names:
        reused_vaccines = db.execute(
            """
            SELECT id
            FROM vaccines
            WHERE short_name = ?
            """,
            reused_vaccine_name,
        )

        if len(reused_vaccines) == 1:
            reused_records = _get_vaccine_level_records(
                db,
                reused_vaccines[0]["id"],
            )

            _add_unique_records(
                all_records,
                reused_records,
                seen_ids,
            )

    # -------------------------------------------------------------
    # 2A. CATEGORY-FILTERED VACCINE-LEVEL REUSE
    # -------------------------------------------------------------

    category_reuse = VACCINE_CATEGORY_EVIDENCE_REUSE.get(
        vaccine["short_name"],
        {},
    )

    for reused_vaccine_name, allowed_categories in category_reuse.items():
        reused_vaccines = db.execute(
            """
            SELECT id
            FROM vaccines
            WHERE short_name = ?
            """,
            reused_vaccine_name,
        )

        if len(reused_vaccines) == 1:
            reused_records = _get_vaccine_level_records(
                db,
                reused_vaccines[0]["id"],
            )

            filtered_records = [
                record
                for record in reused_records
                if record["category"] in allowed_categories
            ]

            _add_unique_records(
                all_records,
                filtered_records,
                seen_ids,
            )

    # -------------------------------------------------------------
    # 3. DISEASE-LEVEL EVIDENCE
    # -------------------------------------------------------------

    disease_names = VACCINE_DISEASE_EVIDENCE.get(
        vaccine["short_name"],
        (),
    )

    for disease_name in disease_names:
        disease_records = _get_disease_level_records(
            db,
            disease_name,
        )

        _add_unique_records(
            all_records,
            disease_records,
            seen_ids,
        )

    # -------------------------------------------------------------
    # 4. COMPONENT-SPECIFIC EVIDENCE
    # -------------------------------------------------------------

    component_contexts = COMPONENT_CONTEXTS.get(
        vaccine["short_name"],
        (),
    )

    for component_context in component_contexts:
        component_records = _get_component_records(
            db,
            component_context,
        )

        _add_unique_records(
            all_records,
            component_records,
            seen_ids,
        )

    # -------------------------------------------------------------
    # 5. CATEGORY-BY-CATEGORY SPECIFICITY
    # -------------------------------------------------------------

    evidence_sections = []

    for category, label in EVIDENCE_CATEGORIES:
        resolved_records = _resolve_category(
            all_records,
            category,
            clinical_profile_id,
        )

        if resolved_records:
            evidence_sections.append(
                {
                    "category": category,
                    "label": label,
                    "items": resolved_records,
                }
            )

    return {
        "vaccine": vaccine,
        "coverage": _get_coverage(db, vaccine["id"]),
        "clinical_profile_id": clinical_profile_id,
        "evidence_sections": evidence_sections,
    }
