# VaxLife

### From clinical knowledge to informed action

An explainable vaccination decision-support and evidence platform built with Python, Flask and SQLite.

**CS50x Final Project - Pelayo de Merlo**

#### Video Demo: https://youtu.be/S3ThvvBPOhk

#### Live Demo: https://vaxlife.onrender.com

The live deployment is a temporary public demonstration environment. Use fictional information only; demo profiles and records are deleted when the demo ends or within 12 hours.

## Description

> **I did not want to build another vaccination record. I wanted to explore how clinical knowledge could be represented explicitly, interpreted computationally and explained transparently.**

VaxLife brings vaccination records, profile-based calendars, rule-based validation and source-linked clinical evidence into one web application.

It helps individuals and families understand:

1. which vaccinations may apply to them;
2. why a result appears;
3. what evidence supports the intervention;
4. what has already been recorded;
5. and what action they may wish to consider next.

Two independent domain components make this possible.

The **Decision Engine** evaluates whether a selected vaccine and dose satisfy the explicit recommendation rules represented for a clinical profile.

The **Evidence Engine** constructs an ordered Evidence Fingerprint explaining the vaccine, the disease or diseases it addresses, expected protection, durability, population impact, residual risk and safety.

These engines deliberately answer different questions:

> **The Decision Engine determines whether a represented rule applies. The Evidence Engine explains the intervention and the evidence around it.**

Personal vaccination records, profile calendars and reminders connect those two systems to everyday use without collapsing recommendation, recorded history and evidence into the same concept.

The application currently supports three clinical profiles:

- Healthy Child;
- Healthy Adult;
- Adult Living with HIV.

The final audited database contains:

- 21 vaccine or immunisation entries;
- 21 disease entries;
- 66 recommendation rules;
- 299 curated evidence records;
- 90 evidence records associated with a clinical-profile context.

These are database records, not counts of independent studies or automatically applicable recommendations. The existence of evidence for a vaccine does not make that vaccine applicable to a clinical profile.

VaxLife is an educational prototype based on selected Spanish vaccination scenarios. It is not a medical device, a prescription system or a replacement for individual assessment by a qualified healthcare professional.

## Why I built VaxLife

> **VaxLife began with a simple but uncomfortable personal experience: as a physician and a father, I realised that one of my children had remained without a scheduled vaccination for almost a year.**

The problem was not indifference or lack of access to medical information. The problem was that vaccination is longitudinal, while healthcare decisions are fragmented across dates, documents, appointments and memory.

Medical knowledge had not been enough to ensure follow-through in my own family. That contradiction became the starting point of the project.

A vaccination calendar can describe a recommendation without ensuring that anyone notices when it becomes relevant. A record can document the past without explaining the present. A guideline can contain the right answer while leaving the individual to locate it, interpret its conditions and remember to act.

The gap is not necessarily between people and information. It is often between information and action.

I wanted to reduce that distance between knowing and doing - not by replacing clinical judgement or personal responsibility, but by giving both of them better support.

VaxLife was therefore organised around three questions:

1. What may apply to me?
2. Why?
3. What should I consider next?

Including adults living with HIV made the problem more demanding and more meaningful. A population label alone cannot describe every person's situation. Age, immune status, exposure and previous vaccination can change different parts of the answer.

Personalisation therefore had to mean more than displaying somebody's name above a generic calendar.

My concern about health misinformation made evidence equally important. I did not want a user to trust a recommendation simply because it appeared on a screen. The user should be able to inspect the explanation, see the source and understand the limits of what the application is claiming.

CS50 teaches that computer science is fundamentally about problem solving. VaxLife became my attempt to apply that principle to a problem I understood simultaneously as a father, a physician and a healthcare executive.

The personal experience identified the gap. Clinical knowledge exposed its complexity. Computer science provided a way to represent the problem, decompose it and build an executable response.

## From vaccination calendar to clinical software

VaxLife began as a vaccination calendar. It became an exercise in translating clinical reasoning into software.

The initial idea appeared simple:

- store vaccines;
- assign them to population groups;
- display a calendar.

That model was not sufficient.

In clinical practice, a recommendation may depend on age, dose, season, risk conditions, immune status, previous vaccination, minimum intervals and product continuity. Software cannot leave these conditions in footnotes or rely on a user to infer them.

At the same time, not every clinically relevant condition could responsibly be implemented in a first version.

I therefore had to decide:

- what belonged in SQLite;
- what belonged in Python;
- what should remain a user-entered record;
- what could be safely reused;
- what had to remain formulation-specific;
- and what should be excluded from the current scope.

This distinction was essential. A recommendation, a vaccination record and a research finding can all refer to the same vaccine, but they are not the same kind of information.

Combining them too early would have made the program simpler to write but harder to understand and trust.

> **The hardest part was not writing more code. It was deciding what the code was allowed to mean.**

## System architecture

VaxLife uses a layered Flask architecture.

| **Layer** | **Main responsibility** |
| --- | --- |
| Flask routes in `app.py` | Authentication, request handling, ownership checks, form validation and orchestration |
| `decision_engine.py` | Evaluation of explicit recommendation rules |
| `evidence_engine.py` | Construction of contextual Evidence Fingerprints |
| SQLite | User state, catalogue data, recommendation rules and curated evidence |
| Jinja templates | Presentation of the resolved application state |
| Shared partials | Reusable navigation, branding, calendar and footer components |
| CSS and limited JavaScript | Responsive presentation and small interface behaviours |

A typical decision request follows this path:

```text
Browser request
    -> Flask validates the request and profile ownership
    -> Decision Engine loads matching SQLite rules
    -> rules are filtered through applicable conditions
    -> the engine returns a structured result
    -> Flask presents the result or performs the authorised action
```

An evidence request follows a different path:

```text
Browser request
    -> Flask identifies the vaccine and optional clinical context
    -> Evidence Engine gathers authorised evidence records
    -> records are deduplicated and resolved by category
    -> the engine returns an ordered Evidence Fingerprint
    -> one shared Jinja template renders the result
```

The architecture prevents Flask routes from becoming the owners of clinical logic. It also prevents templates from deciding whether a vaccination applies or which evidence should replace another record.

## The Decision Engine

### Responsibility

The central vaccination-validation logic lives in `decision_engine.py`.

Its public function is:

```python
validate_vaccination(
    db,
    profile,
    vaccine_id,
    dose_label,
    current_date,
)
```

The function evaluates one selected vaccine and dose against the rules represented for the selected clinical profile.

It receives:

- the database connection;
- the selected profile;
- the vaccine identifier;
- the submitted dose label;
- the date against which applicability should be evaluated.

It returns a consistent dictionary:

```python
{
    "valid": True or False,
    "reason": "STABLE_REASON_CODE",
    "message": "An understandable explanation for the user",
}
```

This output contract allows different Flask routes to use the same clinical decision without reproducing its logic.

### Why I separated it from app.py

During development, I decided that the principal differentiating logic of VaxLife should not remain buried inside a route handler.

A Flask route should coordinate a request. It should not become a second clinical-rule database.

Separating the engine made its responsibility identifiable:

- Flask verifies the request and the authenticated context.
- SQLite stores the represented recommendation rules.
- The Decision Engine executes those rules.
- The route decides what authorised action follows from the result.

This separation also allowed the same function to be reused by:

- Check a vaccination;
- Record a vaccination;
- the complete personalised vaccination calendar;
- reminder validation.

A rule correction can therefore affect every relevant workflow without reproducing the correction in several routes.

### Supporting functions

The module contains three supporting functions.

`calculate_age_in_months` calculates complete chronological months from an ISO date of birth. It does not count the current month until the corresponding day of the month has been reached.

`is_month_inside_season` evaluates both ordinary seasonal windows and windows that cross the end of the calendar year. For example, September to March must include September through December and January through March.

`validation_result` creates the same `valid`, `reason` and `message` structure for every outcome.

These small functions keep date calculations and output construction separate from the main rule pipeline.

### Rule selection

The engine begins by querying `recommendation_rules`.

A rule must match three controlled values:

```text
clinical profile + vaccine + dose label
```

The query is performed inside the engine. `app.py` does not select a rule and does not pass hidden clinical knowledge into the function.

If no matching rule exists, the engine returns:

```text
NO_APPLICABLE_RULE
```

This means that the selected vaccine and dose are not represented as applicable for that clinical profile. It does not mean that the vaccine is universally contraindicated.

Several database rows can represent alternative eligibility paths for the same vaccine and dose. The engine therefore works with a collection of candidate rules rather than assuming that only one row can ever be relevant.

### Sequential rule filtering

I chose a simplified, sequential rule model for the current project.

The effective reasoning can be represented as:

```text
Load rules matching profile + vaccine + dose

If no rules exist:
    reject

If the selected product is Rotarix or RotaTeq:
    reject when the alternative product has already been recorded

Calculate age in complete months and days

Keep rules satisfying minimum age
If none remain:
    reject

Keep rules satisfying maximum age in months or weeks
If none remain:
    reject

Keep non-seasonal rules and seasonal rules valid today
If none remain:
    reject

Keep rules whose sexual-risk requirement is satisfied
If none remain:
    reject

Keep rules whose low-CD4 requirement is satisfied
If none remain:
    reject

If at least one complete rule path remains:
    accept
```

Each stage filters only the rules that survived the previous stage.

The vaccination is accepted when at least one complete rule path remains valid.

This is important because two rules for the same vaccine and dose may represent different valid routes. Failing one route does not automatically invalidate another route that satisfies all of its own conditions.

### Age validation

The engine calculates age once and reuses it.

Minimum age is stored in months.

Maximum age can be represented in months or weeks. The latter is useful for infant recommendations where a broad month calculation would not preserve the intended boundary.

A `NULL` age limit means that the corresponding condition does not restrict that rule.

The engine distinguishes:

- `MINIMUM_AGE_NOT_REACHED`;
- `MAXIMUM_AGE_EXCEEDED`;
- `INVALID_PROFILE_DATE_OF_BIRTH`.

The last outcome is a data-validation failure, not a clinical conclusion.

### Seasonal validation

A rule marked as non-seasonal passes this stage without a seasonal restriction.

A seasonal rule must contain both a start month and an end month.

The engine distinguishes between:

- a correctly configured rule evaluated outside its seasonal window;
- and a seasonal rule whose configuration is incomplete.

These produce different reason codes:

- `OUTSIDE_SEASONAL_WINDOW`;
- `INCOMPLETE_SEASONAL_RULE`.

This distinction prevents a database configuration problem from being presented as an ordinary clinical result.

### Clinical conditions

Sexual-risk and low-CD4 requirements are applied only when a rule explicitly requires them.

A rule with no such requirement is not rejected because the profile lacks that condition.

The corresponding failure codes are:

- `SEXUAL_RISK_REQUIREMENT_NOT_MET`;
- `LOW_CD4_REQUIREMENT_NOT_MET`.

This was an important correction during development. A condition relevant to one recommendation must not silently become a requirement for every vaccine associated with the same profile.

### Alternative rotavirus products

Rotarix and RotaTeq prevent the same disease but represent alternative product schedules.

For these products, the engine queries the profile's recorded vaccinations. If the alternative product has already been recorded, the selected product is rejected with:

```text
ALTERNATIVE_ROTAVIRUS_PRODUCT_RECORDED
```

This is a deliberately narrow use of previous vaccination history. It preserves continuity between two alternative products without pretending that the engine reconstructs every vaccination series.

### What the engine deliberately does not do

The current `recommendation_rules` table contains a `minimum_interval_days` field, but the implemented Decision Engine does not reconstruct complete dose histories or enforce general dose intervals from previous records.

It also does not:

- infer undocumented vaccinations;
- require a complete lifetime record;
- calculate a complete catch-up schedule;
- select the next vaccine automatically;
- interpret laboratory results;
- calculate a reminder date;
- optimise future vaccinations across all possible circumstances.

The submitted dose label participates in the rule lookup, but the engine validates one vaccine and dose at a time.

This boundary is intentional. An incomplete VaxLife record must not be treated as a complete clinical history.

Reducing the engine to behaviour I could understand, test and explain was one of my most important design decisions.

### Practical contribution and learning

My contribution to the Decision Engine was not simply requesting that a function be generated.

I defined and reviewed the behaviour that the function was allowed to implement:

- I separated recommendation logic from Flask presentation.
- I chose a bounded, inspectable, rule-based model.
- I required the three supported clinical profiles to remain independent rule sets.
- I rejected automatic inheritance between Healthy Child, Healthy Adult and Adult Living with HIV.
- I required risk conditions to be applied only where a rule explicitly uses them.
- I identified Rotarix and RotaTeq as alternative products requiring continuity.
- I reduced the intended scope when history reconstruction and catch-up planning exceeded what I could responsibly validate.
- I tested the same engine through checking, recording and calendar workflows.
- I accepted responsibility for the proposed code by reviewing, integrating and validating it in Codespaces.

The result is not a predictive model. It is a transparent execution layer for explicitly represented rules.

## The Evidence Engine

### Responsibility

The Evidence Engine lives in `evidence_engine.py`.

Its public function is:

```python
get_vaccine_evidence(
    db,
    vaccine_id,
    clinical_profile_id=None,
)
```

The function constructs the complete ordered Evidence Fingerprint for one vaccine.

It does not determine whether that vaccine is recommended.

This separation is fundamental:

> **An evidence record can explain a vaccine. It cannot create eligibility.**

The function returns a structure containing:

- the selected vaccine;
- its stored protection targets;
- the optional clinical-profile context;
- the ordered evidence sections resolved for that request.

If the vaccine identifier does not exist, it returns `None`, allowing the Flask route to redirect safely to the Evidence Explorer.

### Why I created a separate engine

An early implementation could have placed the evidence query directly inside `app.py`.

I rejected that direction because evidence resolution had become a domain responsibility of its own.

The application needed to decide:

- where evidence had been stored;
- what entity it described;
- whether it could be reused;
- whether a formulation-specific record could travel to another product;
- whether contextual evidence should replace general evidence;
- and how to prevent duplicates.

That logic did not belong in a route or an HTML template.

I therefore preserved three separate layers:

```text
SQLite
    stores the curated evidence and its metadata

Evidence Engine
    retrieves, combines, deduplicates and resolves the evidence

Jinja template
    presents the already resolved Evidence Fingerprint
```

### Evidence categories

`EVIDENCE_CATEGORIES` defines the approved output order.

The principal categories cover:

- vaccine overview;
- current disease burden;
- disease severity;
- protection from vaccination;
- protection durability;
- population impact;
- what remains after vaccination;
- common reactions;
- serious adverse events.

A separate component-specific adverse-event category can be included when a particular formulation justifies it.

The order is defined in Python rather than left to whichever rows happen to be returned first by SQLite. Individual records also retain a `display_order` value within their stored scope.

### Sources of evidence

The engine can assemble evidence from several scopes.

#### Direct vaccine evidence

`_get_vaccine_level_records` retrieves evidence whose `vaccine_id` refers directly to the selected vaccine.

These rows can include both general and clinical-profile-specific records.

#### Approved vaccine-level reuse

The architecture supports explicit vaccine-level reuse, but the current audited configuration avoids broad inheritance.

The active category-filtered example is MenC. It can reuse the `POPULATION_IMPACT` category from MenACWY without inheriting the complete MenACWY Evidence Fingerprint.

This narrow mapping demonstrates an important principle:

> **Reuse should be authorised at the smallest clinically defensible scope.**

#### Disease-level evidence

`VACCINE_DISEASE_EVIDENCE` maps a formulation to the disease-level evidence that it may use.

This supports vaccines covering one or several diseases, including combination vaccines such as Hexavalent, DTPa-IPV and MMR.

The mapping is an evidence relationship. It must never be used to infer that the vaccine belongs to a recommendation profile.

`_get_disease_level_records` deliberately excludes component-specific adverse events so that a formulation-specific safety finding cannot spread through a general disease relationship.

#### Component-specific evidence

Some safety evidence belongs to a particular formulation context.

`COMPONENT_CONTEXTS` currently restricts these records to approved contexts for:

- Hexavalent;
- DTPa-IPV.

`_get_component_records` retrieves a component-specific adverse event only when its stored `vaccine_context` matches the authorised formulation context.

This prevents a safety statement about one combination product from being shown automatically for every vaccine containing a related antigen.

### Deduplication

The engine can encounter the same evidence record through more than one legitimate retrieval path.

`_add_unique_records` uses the evidence-record identifier to append each record only once while preserving the original dictionaries and their retrieval order.

Deduplication occurs before the final category resolution.

This prevents duplicated content without treating two different records with similar wording as though they were necessarily the same evidence.

### Category-by-category contextual resolution

`_resolve_category` resolves one category at a time.

Its rule is:

```text
If a clinical profile was supplied
and profile-specific records exist for this category:
    return the profile-specific records

Otherwise:
    return the general records
```

General and contextual versions of the same category are not displayed together.

This means that contextual evidence replaces general evidence selectively. It does not require a completely duplicated page for every vaccine and profile combination.

For example, a clinical profile may justify different evidence for disease burden, expected protection or residual risk while the general safety evidence remains appropriate.

This approach permits meaningful personalisation without manufacturing differences that the evidence does not support.

### Complete resolution pipeline

The complete process can be represented as:

```text
Retrieve the vaccine
If it does not exist:
    return None

Collect direct vaccine evidence

Add explicitly authorised vaccine-level reuse

Add explicitly authorised category-filtered reuse

Add mapped disease-level evidence

Add approved formulation-specific component evidence

Deduplicate all records by database identifier

For each evidence category in the approved order:
    use profile-specific records when available
    otherwise use general records

Return vaccine, coverage, context and ordered sections
```

The engine's private helper functions make each part inspectable:

- `_get_vaccine`;
- `_get_coverage`;
- `_get_vaccine_level_records`;
- `_get_disease_level_records`;
- `_get_component_records`;
- `_add_unique_records`;
- `_resolve_category`.

### Public and contextual entry routes

The route into the Evidence Fingerprint matters.

Opening a vaccine from the public Evidence Explorer normally calls the engine without a clinical-profile identifier. The engine therefore resolves the general Evidence Fingerprint.

Opening the same vaccine from a personal calendar can pass the profile's clinical context. The engine then considers profile-specific evidence for each category.

The route must still verify that the requested profile belongs to the authenticated account. Context is not accepted merely because an identifier appears in the URL.

### Practical example: PPSV23 and HIV

PPSV23 demonstrated why the Evidence Engine needed category-level resolution.

The existence of pneumococcal evidence did not mean that evidence derived predominantly from paediatric conjugate-vaccine contexts could be presented as the complete explanation for adult PPSV23 vaccination.

For an Adult Living with HIV context, the Evidence Fingerprint can present profile-specific records for categories such as:

- disease burden;
- disease severity;
- expected protection;
- durability;
- residual risk.

Where no separate HIV-specific safety estimate is justified, the engine can retain appropriate general PPSV23 safety evidence.

This is not a mixture assembled by the template. It is the result of the Evidence Engine resolving each category before presentation.

### Practical contribution and learning

My contribution to the Evidence Engine involved defining the meaning and limits of reuse.

In particular:

- I decided that the evidence architecture should remain separate from Flask routes.
- I chose to store the curated clinical narrative in SQL rather than in static HTML pages or large Python strings.
- I required evidence and recommendation membership to remain independent.
- I challenged outputs where technically valid reuse produced a clinically misleading story.
- I rejected broad reuse between paediatric conjugate-vaccine evidence and adult PPSV23.
- I rejected the use of a paediatric Hexavalent safety profile as the general explanation for adult hepatitis B vaccination.
- I required contextual evidence to replace general evidence only in the categories where the context materially changed the answer.
- I preserved general evidence where no justified contextual replacement existed.
- I accepted intentional MenC reuse only at an explicitly approved category.
- I required component-specific adverse events to remain tied to formulation context.
- I audited missing, duplicate and competing evidence records through SQL queries and page review.

These interventions required increasing command of both the clinical meaning and the implementation.

The engine became useful not because it could reuse everything, but because it could distinguish what was safe to reuse from what had to remain specific.

## The Evidence Fingerprint

A VaxLife Evidence Fingerprint is a clinical story rather than a product leaflet.

It is organised around connected questions:

| **Evidence dimension** | **Question** |
| --- | --- |
| Vaccine overview | What is this intervention? |
| Current disease burden | How present is the disease now? |
| Disease severity | Why can the disease matter? |
| Protection from vaccination | How much protection is expected? |
| Protection durability | How long may protection last? |
| Population impact | What happened when vaccination was introduced? |
| What remains after vaccination | What risk or uncertainty remains? |
| Common reactions | What reactions are expected? |
| Serious adverse events | What uncommon serious risks require context? |

Formulation-specific component evidence can enrich the safety explanation when it is clinically justified.

Every displayed record can contain:

- a headline;
- an explanatory description;
- a source name;
- a source URL;
- an explicit display order;
- an optional clinical-profile context;
- and an optional formulation context.

The headline communicates the central finding. The description provides the context needed to interpret it.

The purpose is informed choice - not reassurance at any cost and not alarm through isolated numbers.

## The user experience

### Explore before creating an account

Visitors can use the public areas without entering personal information.

The public experience includes:

- Vaccination Calendars;
- the Evidence Explorer;
- Evidence Fingerprints;
- FAQ;
- About.

Public calendars describe population-level programmes. They do not claim to have evaluated an individual's complete vaccination history.

The public Adult Living with HIV calendar includes an explanation of its scope. It does not reproduce the entire childhood programme. It contains vaccinations that remain specifically relevant in adulthood because of HIV, immune status, age, susceptibility, incomplete previous protection or another represented condition.

### Bring records and recommendations together

One authenticated account can manage several individual profiles.

For a selected profile, the Personal Vaccination Record brings together:

- vaccinations recorded by the user;
- the relevant profile calendar;
- applicability states generated through the Decision Engine;
- Evidence Fingerprints;
- future reminder dates.

The principal calendar states are:

- **Recorded**
- **May apply now**
- **Does not currently apply**

A recorded vaccination is an event entered by the user. It is not laboratory proof of immunity.

"Does not currently apply" describes the outcome of VaxLife's represented rules. It is not a universal contraindication or a complete clinical judgement about the person.

A proposed vaccination passes through server-side validation before it is inserted. The confirmation page then connects the new record with the profile's history and complete calendar.

### Keep a future action visible

For a vaccination classified as currently applicable, a user can select a future reminder date.

The reminder is checked again on the server before it is stored.

A profile can have one active reminder for each vaccine. Selecting a new date updates the existing reminder rather than creating an unexplained duplicate.

The MVP stores the date for later consultation inside VaxLife. It does not send email, telephone or device notifications.

The selected date is not presented as a clinically calculated administration date. This keeps an organisational feature separate from dosing logic the system has not implemented.

## Database design

SQLite serves two different purposes:

1. application persistence;
2. structured clinical knowledge storage.

The database contains 11 application tables, in addition to SQLite's internal `sqlite_sequence` table.

| **Domain** | **Tables** | **Responsibility** |
| --- | --- | --- |
| Accounts and people | `accounts`, `profiles` | Authenticated accounts and the individuals managed by each account |
| Clinical context and rules | `clinical_profiles`, `recommendation_rules` | Supported populations and explicit rule conditions |
| Interventions and coverage | `vaccines`, `diseases`, `vaccine_diseases`, `vaccine_coverage` | Catalogue identity and relationships between interventions, diseases and protection targets |
| Recorded events | `vaccination_records` | Vaccinations explicitly entered for a profile |
| Clinical explanation | `vaccine_evidence` | Evidence categories, text, sources, URLs, context and order |
| Future intentions | `reminders` | User-selected future dates linked to a profile and vaccine |

One account can manage several profiles.

Each profile refers to a clinical rule set without becoming that rule set.

Vaccines can relate to several diseases, while the same disease can be addressed by different interventions.

The model preserves an important distinction:

> **What is recommended, what was recorded and what is known are related, but they are not interchangeable.**

### Why I put the vaccine evidence in SQL

One of my most consequential decisions was to make the clinical narrative part of the structured knowledge model.

I did not want each vaccine explanation to exist as a separate HTML page or as repeated Python strings.

The `vaccine_evidence` table stores:

- category;
- headline;
- description;
- source;
- source URL;
- display order;
- optional vaccine relationship;
- optional disease relationship;
- optional formulation context;
- optional clinical-profile context.

The narrative therefore remains data that the Evidence Engine can retrieve and resolve before the template displays it.

Static interface labels and navigation text remain in the presentation layer.

This approach required more work than copying paragraphs into pages. I had to decide what every record described and when its content could legitimately be reused.

A disease, a vaccine, a component and a specific formulation are related, but they are not equivalent evidence subjects.

The benefit is that evidence can be corrected at its source without editing every page that uses it. The database also makes omissions, competing records, contextual alternatives, source attribution and ordering inspectable through queries.

### What the SQL audits taught me

SQL auditing became part of the clinical review process.

I learned to distinguish:

- a missing relationship;
- an intentionally indirect relationship;
- an authorised reuse path;
- an orphaned record;
- a duplicate;
- and two competing records that required a clinical decision.

Evidence without a direct `vaccine_id` is not necessarily orphaned if it has a valid disease-level relationship and the Evidence Engine deliberately retrieves it.

MenC demonstrated intentional indirect reuse. Hexavalent demonstrated the opposite complexity: one intervention could require evidence assembled from several diseases together with formulation-specific information.

I also had to keep contextual evidence separate from recommendation membership. The existence of HIV-specific evidence for an intervention does not add that intervention to the supported HIV calendar.

SQL therefore became more than storage. It became a way to examine my assumptions.

A structurally valid row was necessary. The harder question was whether the relationship expressed the right clinical meaning.

## Design decisions that changed the project

### Clinical truth before convenient reuse

The evidence architecture made reuse possible. Clinical review showed why reuse was not always correct.

PPSV23 could not inherit a predominantly paediatric conjugate-vaccine explanation simply because both addressed pneumococcal disease.

Adult hepatitis B vaccination could not inherit the complete reactogenicity profile of a paediatric Hexavalent formulation merely because hepatitis B was one of its components.

I challenged these outputs and required adult- and formulation-appropriate evidence while preserving genuinely reusable information.

I had initially accepted an architecture that made broader reuse attractive. Reviewing the actual output taught me where that abstraction had to stop.

> **Clinical truth takes precedence over architectural convenience.**

### The same disease does not mean the same intervention

Rotarix and RotaTeq prevent the same disease and can use appropriate disease-level evidence, but they are alternative products with different schedules.

Once one product has been recorded, the Decision Engine prevents the other from being treated as another routine dose in the same series.

The catalogue also distinguishes infant RSV immunisation with nirsevimab from adult RSV vaccination. Nirsevimab is a long-acting monoclonal antibody providing passive protection; it is not simply a paediatric formulation of the adult vaccines.

A shared disease name does not erase the difference between interventions.

### Personalisation must earn its complexity

A different clinical profile does not automatically justify a completely different Evidence Fingerprint.

Some contexts change eligibility. Others change disease burden, expected protection, durability or residual risk. Some do not justify changing the safety explanation.

The Evidence Engine therefore resolves context category by category.

> **Profile-specific evidence should replace general evidence only where the clinical context materially changes the answer.**

Personalisation is valuable when it preserves a meaningful difference - not when it merely multiplies content.

### Simplifying the engine was a design achievement

Early plans included:

- reconstructing assumed vaccination histories;
- more extensive catch-up reasoning;
- automatic dose-interval interpretation;
- more ambitious future-action planning;
- external reminder delivery.

That scope would have produced a larger system than I could responsibly explain and validate at this stage.

I deliberately reduced it.

The implemented product concentrates on:

- explicit user records;
- inspectable database rules;
- current applicability;
- understandable explanations;
- user-selected reminders.

Assumed vaccinations are not manufactured as recorded events. Reminder delivery is not claimed when it has not been implemented.

This was not a retreat from the original problem. It was a decision to build a foundation I could defend before extending it into a more powerful clinical system.

## Code organisation

The submitted project contains a small Flask application with two dedicated domain engines.

| **File or directory** | **Purpose** |
| --- | --- |
| `app.py` | Flask routes and orchestration for authentication, profiles, calendars, vaccination checks, recording, confirmations, history, reminders, deletion, Evidence Fingerprints, FAQ and About |
| `decision_engine.py` | Age calculation, seasonal interpretation, rule selection, sequential applicability filtering and structured validation results |
| `evidence_engine.py` | Evidence retrieval, approved reuse, deduplication, category ordering and contextual resolution |
| `helpers.py` | Shared support functionality, including authentication protection for private routes |
| `vaxlife.db` | User data, catalogue, recommendation rules, coverage relationships and curated evidence |
| `README.md` | Project purpose, implementation, decisions, limitations and authorship |
| `static/styles.css` | Shared styling, responsive layouts, calendars and Evidence Fingerprint presentation |
| `static/image/` | VaxLife branding and author image assets |
| `templates/` | Jinja templates for public and authenticated workflows |
| `templates/partials/` | Reusable presentation fragments |

### Main templates

| **Template or group** | **Purpose** |
| --- | --- |
| `index.html` | Public home page |
| `vaccination_calendars.html` | Public profile-based vaccination calendars |
| `safety_risks.html` | Public Evidence Explorer |
| `vaccine_safety_risks.html` | Shared data-driven Evidence Fingerprint |
| `about.html`, `faq.html` | Project explanation, transparency and limitations |
| `register.html`, `login.html`, `account.html` | Account creation, authentication and account management |
| `create_profile.html`, `profile.html` | Profile creation and profile actions |
| `vaccination_record.html`, `vaccination_record_access.html` | Entry to the personal record and record overview |
| `profile_vaccination_calendar.html` | Complete contextual calendar for one profile |
| `check_vaccination.html` | Informational validation without inserting a record |
| `record_vaccination.html` | Validation and recording workflow |
| `vaccination_confirmation.html` | Confirmation after a successful insertion |
| `vaccination_history.html` | Stored vaccination history |
| `vaccination_action_placeholder.html` | Bounded placeholder for unsupported actions |

### Reusable partials

The application uses reusable Jinja partials for:

- branding;
- application headers;
- application footers;
- action navigation;
- personalised calendar presentation;
- repeated interface structure.

The Evidence Fingerprint is one template populated by the Evidence Engine. It is not a collection of separately maintained pages.

A correction to the shared rendering can therefore affect multiple vaccines without editing them individually.

The final Fingerprint preserves its compact page-specific brand treatment and reuses the common footer. Reuse was applied where the responsibility was genuinely shared rather than forcing every page into the same composition.

## Computer science concepts applied

### Abstraction

Clinical concepts are represented through data structures, database relationships and reusable functions.

Instead of creating an isolated workflow for every vaccine, VaxLife uses common rule and evidence models.

### Algorithms

The Decision Engine progressively filters alternative rule paths according to explicit conditions.

The Evidence Engine gathers records from authorised scopes, removes duplicate identifiers and selects the most specific valid evidence for every category.

### Relational modelling

Primary keys, foreign keys and associative relationships connect accounts, profiles, clinical contexts, vaccines, diseases, coverage, recommendation rules, evidence, records and reminders.

These entities remain related without being collapsed into one table.

### State

The application distinguishes stable reference knowledge from changing user state.

Recommendation rules remain separate from personal vaccination history. Both remain separate from educational evidence.

### Server-side validation

Browser controls improve usability, but Python remains the authority.

Submitted values, authenticated ownership and clinical applicability are checked on the server before a record or reminder is written.

### Decomposition and modularity

Request orchestration, decision logic, evidence resolution, persistence and presentation have distinct responsibilities.

This makes it possible to identify where an incorrect result originated.

### Reuse with boundaries

The project demonstrated that reuse is not automatically good design.

The quality of an abstraction depends on the boundary it preserves.

### Iterative problem solving

Several early models produced computationally consistent but clinically misleading results.

Reviewing and correcting them was how the architecture became more mature.

## Security and validation

VaxLife uses authenticated Flask sessions and password hashing.

Private profile queries verify both the requested profile identifier and the authenticated account that owns it.

This prevents one signed-in account from retrieving another account's profile by changing a URL parameter.

Database queries use parameterised SQL.

The authentication flow uses a generic login error so that it does not disclose whether a submitted email address exists.

Passwords are stored as hashes rather than plaintext.

Clinical validation introduces a second trust boundary. An input can be syntactically valid and still fail the represented recommendation rule.

VaxLife communicates that distinction instead of storing every technically acceptable request as though it were clinically applicable.

The application remains a prototype. These safeguards do not constitute the security, privacy, governance or regulatory assessment required for production use with real health information.

## Health data control and deletion

VaxLife works with potentially sensitive information:

- personal profiles;
- immune status;
- vaccination history;
- health-related reminders.

Deletion is therefore part of the product's data design rather than a peripheral account setting.

The application provides three separate levels of control.

### Delete one vaccination record

A user can correct an incorrectly recorded vaccination without affecting the remainder of the profile.

The personalised calendar then reflects the remaining history.

### Delete one profile

A user can remove one person's profile together with its vaccination records and reminders while preserving the account and any other profiles.

### Delete the complete account

A user can remove the account and all associated profiles, records and reminders. The authenticated session is then cleared.

All deletion operations use authenticated, POST-only routes.

Before deletion, the application verifies the authenticated context and ownership of the requested resource.

Dependent reminders and vaccination records are removed before their parent profiles, and profiles are removed before the account.

Reference data remains untouched because vaccines, diseases, rules and evidence belong to the VaxLife knowledge model rather than to an individual user.

## Validation and quality assurance

Development included checks at several levels:

- Python compilation;
- direct execution of both engines;
- Flask route loading;
- SQL integrity and foreign-key checks;
- audits of recommendation rules;
- audits of evidence categories and ordering;
- checks for duplicate or competing evidence;
- comparison of general and contextual Evidence Fingerprints;
- comparison of public and authenticated entry routes;
- review of rule-to-profile relationships;
- review of vaccine-to-disease relationships;
- validation across vaccine titles and formulations;
- confirmation that evidence changes did not alter recommendation membership;
- confirmation that related formulations did not inherit inappropriate evidence;
- authenticated smoke testing;
- verification that validation did not modify the database unexpectedly.

A final post-clean-up smoke test completed 75 checks without failures. It loaded the Flask application, rendered the active templates, opened all 21 Evidence Fingerprints and verified authenticated workflows while confirming that the database remained unchanged.

A documented database checkpoint also passed eight SQL audits without requiring structural changes. Later clinical review still identified evidence that needed correction.

This produced one of the most important lessons of the project:

> **Structural integrity does not guarantee that the selected evidence answers the right clinical question.**

A table can satisfy its constraints. A query can execute. An engine can return a deterministic result. The clinical interpretation can still be wrong.

The working method therefore became:

1. inspect the current state;
2. define the intended meaning;
3. make a bounded change;
4. execute a focused test;
5. inspect the result;
6. proceed only when both the code and the clinical interpretation remain defensible.

These checks represent development quality assurance. They are not independent clinical validation or certification for real-world medical use.

## Front-end architecture and debugging

The final visual review exposed inconsistent horizontal positioning between Evidence Fingerprints with vaccine names of different lengths.

My initial hypothesis focused on the shared header and the size occupied by variable titles. Reducing or restoring the header did not explain the behaviour across all vaccines.

When successive local overrides failed to produce a consistent result, I stopped the patching process and required the complete CSS cascade to be inspected across several representative vaccines.

The root cause was structural. A later grid rule allowed the width of the title column to depend on its content while the complete grid remained centred. Different vaccine names therefore changed the width and starting position of the layout. The hero and the main content also used different horizontal coordinate systems.

The final correction restored a stable structure and common alignment without introducing vaccine-specific offsets.

> **Structure should determine position. Variable content should live inside that structure, not redefine it.**

The stylesheet had accumulated overlapping rules and repeated overrides during iterative development. I decided not to perform a late comprehensive rewrite after the accepted layout had been validated.

The remaining CSS debt is documented for future controlled refactoring. Preserving the stable interface was a release decision, not a claim that the stylesheet is architecturally complete.

## The work behind the interface

I built VaxLife alongside hospital responsibilities and family life, often during evenings extending into the early hours of the morning.

Much of that work is invisible in the final interface.

It involved returning to a source, checking a relationship, challenging an apparently reasonable result and reopening a page that looked complete but told the wrong clinical story.

I began the project with substantially more experience in clinical and organisational judgement than in programming.

Becoming a beginner again required patience and humility:

- understanding how a request travelled through Flask;
- understanding why a query returned a record;
- deciding what a function should own;
- learning why successful execution did not guarantee a correct answer;
- and distinguishing an attractive abstraction from a defensible one.

Python, SQL and Flask became practical tools rather than course topics.

Relational modelling forced me to distinguish entities I had initially grouped together. Server-side validation made trust boundaries concrete. Modularity became a question about preserving meaning rather than merely reducing lines of code.

## Authorship and AI-assisted development

VaxLife was conceived and clinically directed by me, **Pelayo de Merlo**, as my CS50x Final Project.

I defined the problem, product purpose, clinical scope and principal architectural boundaries. I reviewed the outputs and decided which proposed changes to accept, revise or reject.

### My practical contribution

My authorship is best demonstrated through concrete decisions and interventions.

| **Contribution** | **How it appears in the implementation** |
| --- | --- |
| Defined the product problem | VaxLife connects longitudinal vaccination, personal records, explainable rules, evidence and follow-through |
| Separated eligibility from evidence | Independent `decision_engine.py` and `evidence_engine.py` modules |
| Kept clinical logic out of routes | `app.py` imports and reuses the two public engine functions |
| Chose a bounded Decision Engine | Sequential filtering of explicit rules rather than prediction or undocumented-history reconstruction |
| Defined independent clinical profiles | No automatic inheritance between Healthy Child, Healthy Adult and Adult Living with HIV |
| Controlled conditional rules | Sexual-risk and low-CD4 requirements apply only where SQLite explicitly requires them |
| Preserved product continuity | Rotarix and RotaTeq are treated as alternative schedules |
| Put clinical narrative in SQL | 299 structured, source-linked evidence records resolved by one engine |
| Defined evidence reuse boundaries | Disease-level reuse, category-filtered MenC reuse and formulation-specific component contexts |
| Corrected clinically misleading reuse | Adult HepB, Hexavalent and PPSV23 evidence were separated where necessary |
| Controlled personalisation | Context replaces general evidence category by category rather than duplicating complete pages |
| Reduced unsupported scope | Catch-up reconstruction, interval calculation and notification delivery were excluded from the implemented claims |
| Designed data control | Separate deletion of records, profiles and accounts |
| Reduced presentation duplication | Shared Jinja partials and one data-driven Evidence Fingerprint template |
| Directed debugging | Failed local CSS patches were replaced by a full-system investigation across variable content |
| Exercised release judgement | The validated interface was frozen and broad CSS refactoring deferred |

These decisions required increasing control of the project's architecture and details.

Clinical experience helped me recognise when an output did not make sense. Learning the implementation allowed me to identify which layer should be responsible for correcting it.

### AI contribution

ChatGPT and Codex contributed substantially to:

- drafting code;
- explaining unfamiliar syntax;
- proposing implementation alternatives;
- debugging;
- structuring SQL audits;
- organising clinical research;
- reviewing repeated patterns;
- and refining documentation.

That contribution was not limited to spelling corrections or occasional suggestions.

AI assistance helped me attempt a more ambitious project and supported learning across Python, SQL, Flask, HTML and CSS.

I do not believe this contribution should be hidden or artificially minimised.

However, generated code did not make decisions automatically correct.

AI could propose a valid query whose clinical reuse was inappropriate. It could produce a plausible CSS patch that did not address the controlling rule. It could write a fluent explanation that exceeded what a source supported.

The productive learning occurred when I:

- traced a result;
- compared it with the intended behaviour;
- challenged an assumption;
- returned to the database or source;
- rejected an unsuitable abstraction;
- or reduced the scope of a proposed feature.

### Mistakes and corrections

I did not understand every implementation detail at the beginning, and I do not claim that every decision was correct on the first attempt.

Some early plans exceeded a defensible MVP.

Some evidence reuse was too broad.

Some explanations did not sufficiently distinguish recommendation from evidence.

During visual debugging, I initially accepted a header-size hypothesis that did not explain all vaccine pages.

These mistakes are part of my contribution to the project history because I remained responsible for the changes I accepted.

Progress came from recognising when a method was failing and changing how I evaluated its results.

I learned to ask more precise questions:

- What does this function own?
- Which database relationship makes this record appear?
- Does contextual evidence alter an explanation or a recommendation?
- Is a missing direct relationship intentional?
- Which rule actually controls the result?
- What test would demonstrate that this proposed solution is wrong?

### What AI assistance does not imply

AI-assisted development is separate from VaxLife's runtime behaviour.

VaxLife does not use a generative model to make recommendations.

The application evaluates explicit SQLite rules through deterministic Python functions and presents curated, source-linked evidence.

The relevant Python modules and templates contain AI-assistance disclosures. This README also benefited from AI-assisted drafting and editorial refinement.

The experiences, clinical decisions, scope choices, reviews and accepted claims remain mine to understand and defend.

> **The tools expanded what I could attempt. They did not remove my responsibility for what the project claims or how it behaves.**

## Scope and limitations

VaxLife represents selected Spanish vaccination scenarios across three supported clinical profiles.

It does not implement every:

- regional variation;
- contraindication;
- product substitution;
- risk group;
- catch-up pathway;
- laboratory interpretation;
- or shared clinical decision.

Oncology and Travel Medicine remain deliberately unsupported future profile categories.

The application is not:

- a national immunisation registry;
- a diagnostic service;
- a prescription system;
- a laboratory-result interpreter;
- a comprehensive reconstruction of lifetime vaccination;
- a certified clinical decision-support system.

"Does not currently apply" is a statement about the rules represented in VaxLife. It is not a universal judgement about a vaccine or person.

Rules and evidence require maintenance. The application does not automatically update when official recommendations or scientific evidence change.

Evidence quality is heterogeneous. General and contextual evidence differ in strength and completeness. Where a reliable specific estimate is unavailable, the application should preserve that uncertainty rather than hide it.

Before real-world deployment, VaxLife would require:

- independent clinical validation;
- security and privacy review;
- production infrastructure;
- accessibility testing;
- regulatory assessment where applicable;
- version control and governance for clinical rules;
- evidence review dates;
- and a defined maintenance process.

These boundaries are part of the design. In healthcare, knowing what a system does not determine is as important as knowing what it does.

## Running the application

VaxLife uses Python, Flask, SQLite, SQL, Jinja, HTML, CSS and limited client-side JavaScript.

Within the configured CS50 development environment, navigate to the `VaxLife` directory containing `app.py` and `vaxlife.db`.

Run:

```text
flask run
```

Open the URL printed by Flask.

A visitor can explore:

- public vaccination calendars;
- the Evidence Explorer;
- Evidence Fingerprints;
- FAQ;
- About.

After registration, a user can:

1. create a supported profile;
2. open its Personal Vaccination Record;
3. inspect the complete profile calendar;
4. check a proposed vaccination;
5. record a validated vaccination;
6. review the confirmation and stored history;
7. save a future reminder date;
8. open an Evidence Fingerprint in the relevant context;
9. delete a vaccination record;
10. remove a profile;
11. delete the complete account.

The populated `vaxlife.db` file is part of the application's knowledge base, not optional empty storage.

Synthetic profiles and vaccination events should be used when demonstrating the prototype.

These instructions describe the development environment, not a production deployment procedure.

## Future development

The architecture supports controlled expansion.

Potential next steps include:

- additional profiles such as Oncology and Travel Medicine;
- reproducible database migrations;
- stronger automated functional testing;
- visual regression testing;
- controlled CSS modularisation;
- versioned clinical guidelines;
- provenance and review dates for recommendation rules;
- evidence expiry and review dates;
- richer but carefully bounded catch-up logic;
- general dose-interval validation;
- contraindication and shared-decision pathways;
- reliable email or device reminder delivery;
- regional and multilingual support;
- broader accessibility testing;
- interoperability with healthcare records;
- secure production deployment;
- formal clinical governance.

Expansion should increase what the system can responsibly support rather than merely increasing the number of features shown.

Future development should preserve the principles established during this project:

- recommendations must remain traceable;
- evidence must remain sourced;
- uncertainty must remain visible;
- recorded history must remain distinct from inferred history;
- personalisation must represent a real clinical difference;
- clinical meaning must remain more important than technical convenience.

## Final reflection

VaxLife began with a missed vaccination. It became a lesson in what it takes to turn knowledge into something another person can use.

The father in me identified the problem.

The physician questioned the clinical meaning.

The healthcare executive asked how an intention becomes action.

The computer-science student had to make those questions explicit enough for software to process.

The result remains a prototype, but it demonstrates the chain I wanted to learn how to build:

```text
human context
    -> structured data
    -> explicit rules
    -> deterministic computation
    -> understandable explanation
    -> informed action
```

I learned that explainability cannot be added only at the end.

An explanation cannot repair a decision whose data model has already lost the relevant distinction. Explainability begins in the entities, relationships, rules and boundaries before it reaches the screen.

I also learned to recognise when my own approach was contributing to a problem: accepting a convenient abstraction too broadly, pursuing an explanation after the evidence no longer supported it, or allowing successive patches to replace diagnosis.

Correcting those habits was as important as correcting the code.

Working with AI made the project larger and the learning more accessible. The meaningful progress came from developing better judgement about what to ask, what to test, what to change and what to refuse.

The central achievement is not the number of routes, tables, rules or evidence records.

It is the construction of a coherent, inspectable chain between a person's context, structured clinical knowledge, a deterministic decision and an explanation whose meaning can be defended.

VaxLife shows that healthcare knowledge can be made computational without becoming opaque, and personalised without becoming arbitrary.

The ambition remains the same:

> **No one should remain unprotected because the right action was lost between a calendar, a document, an appointment and memory.**
