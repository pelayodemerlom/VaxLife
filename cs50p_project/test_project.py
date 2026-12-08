# IMPORTS

from project import normalize_text, prepare_options, search_by_prefix

# TEST 1: NORMALIZE TEXT

# Check that uppercase characters are converted to lowercase
# Check that vowel accents are removed
# Check that leading and trailing spaces are removed
# Check that multiple spaces are reduced to a single space
# Check that hyphens are replaced with spaces
# Check that ñ is preserved
# Check that empty input returns an empty string

def test_normalize_text():
    assert normalize_text("TETANUS") == "tetanus"
    assert normalize_text("tétanus") == "tetanus"
    assert normalize_text("  tetanus  ") == "tetanus"
    assert normalize_text("whooping   cough") == "whooping cough"
    assert normalize_text("SARS-CoV-2") == "sars cov 2"
    assert normalize_text("ñ") == "ñ"
    assert normalize_text("") == ""

# TEST 2: PREPARE SEARCH OPTIONS

# Load the search options from catalog.json
# Check that the result is a list
# Check that the catalogue contains 178 options
# Check that the first option has the expected structure and values
# Create an empty list to store vaccine IDs
# Iterate through the prepared options
# Find all options matching "whooping cough"
# Append their vaccine IDs to the list
# Check that both expected vaccine IDs are preserved

def test_prepare_options():
    options = prepare_options("catalog.json")

    assert isinstance(options, list)
    assert len(options) == 178

    assert options[0] == {
        "term": "hexavalent",
        "label": "Hexavalent",
        "vaccine_id": 1,
    }

    vaccine_ids = []

    for option in options:
        if option["term"] == "whooping cough":
            vaccine_ids.append(option["vaccine_id"])

    assert vaccine_ids == [1, 2]

# TEST 3: SEARCH BY PREFIX

# Load the prepared search options from catalog.json
# Search for "whoop" and check that two suggestions are returned
# Check that the suggestions have the expected vaccine IDs
# Check that a normalized input returns the same results
# Search for "hpv" and check that only one suggestion is returned
# Check that the HPV suggestion has the correct vaccine ID
# Check that an unknown prefix returns an empty list
# Check that an empty prefix returns an empty list

def test_search_by_prefix():
    options = prepare_options("catalog.json")

    suggestions = search_by_prefix("whoop", options)

    assert len(suggestions) == 2
    assert suggestions[0]["vaccine_id"] == 1
    assert suggestions[1]["vaccine_id"] == 2

    assert search_by_prefix("  WHÓOP  ", options) == suggestions

    suggestions = search_by_prefix("hpv", options)

    assert len(suggestions) == 1
    assert suggestions[0]["vaccine_id"] == 11

    assert search_by_prefix("xyz", options) == []
    assert search_by_prefix("", options) == []
