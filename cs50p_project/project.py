# IMPORTS

import json

# MAIN FUNCTION

# Load the prepared search options from catalog.json
# Display a welcome message
# Create a loop to allow multiple searches
# Ask the user to enter a search term
# Exit the loop if the user types "exit"
# Search for matching options using search_by_prefix()
# If no suggestions are found, display a message
# Otherwise, iterate through the suggestions
# Display the label of each matching option
# Repeat until the user exits the program

def main():
    options = prepare_options("catalog.json")

    print("VaxLife Evidence Search")
    print("Type 'exit' to quit.")

    while True:
        prefix = input("\nSearch: ")

        if normalize_text(prefix) == "exit":
            break

        suggestions = search_by_prefix(prefix, options)

        if not suggestions:
            print("No matching evidence cards found.")

        else:
            for suggestion in suggestions:
                print(suggestion["label"])

# FUNCTION 1: NORMALIZE TEXT

# Define a function that receives a string
# Convert all characters to lowercase
# Remove accents from vowels while preserving ñ
# Replace hyphens with spaces
# Split the text into individual words
# Join the words using a single space
# Return the normalized text

def normalize_text(text):
    text = text.lower()

    text = remove_accents(text)

    text = text.replace("-", " ")

    text = " ".join(text.split())

    return text


# HELPER FUNCTION: REMOVE ACCENTS

# Define a function that receives a string
# Create a dictionary mapping accented vowels to unaccented vowels
# Iterate through each key-value pair in the dictionary
# Replace each accented vowel with its corresponding unaccented vowel
# Return the text without vowel accents

def remove_accents(text):
    accents = {
        "á": "a",
        "é": "e",
        "í": "i",
        "ó": "o",
        "ú": "u",
    }

    for accent, vowel in accents.items():
        text = text.replace(accent, vowel)

    return text


# FUNCTION 2: PREPARE SEARCH OPTIONS

# Define a function that receives the catalogue file path
# Open the JSON catalogue in read mode
# Load the JSON data into Python
# Create an empty list to store the search options
# Iterate through each entry in the catalogue
# Normalize the search term using normalize_text()
# Preserve the original display label
# Preserve the vaccine ID
# Append the prepared option to the list
# Return the list of prepared search options

def prepare_options(catalog_path):
    with open(catalog_path, "r", encoding="utf-8") as file:
        catalog = json.load(file)

    options = []

    for entry in catalog:
        option = {
            "term": normalize_text(entry["term"]),
            "label": entry["label"],
            "vaccine_id": entry["vaccine_id"],
        }

        options.append(option)

    return options

# SEARCH CATALOGUE DESIGN

# Identify the 21 existing VaxLife evidence cards
# Identify vaccine names and abbreviations
# Identify diseases and common names
# Identify pathogens and abbreviations
# Define all search terms in English
# Normalize all search terms
# Associate each term with its corresponding vaccine IDs
# Define a display label for each search option
# Create one dictionary per term and vaccine ID
# Store all dictionaries in a JSON list

# FUNCTION 3: SEARCH BY PREFIX

# Define a function that receives a prefix and the prepared search options
# Normalize the prefix using normalize_text()
# Return an empty list if the prefix is empty
# Create an empty list to store matching suggestions
# Create an empty set to store vaccine IDs already included
# Iterate through each search option
# Check if the search term starts with the prefix
# Check if the vaccine ID has not already been included
# Append the matching option to the suggestions list
# Add the vaccine ID to the set
# Return the list of matching suggestions

def search_by_prefix(prefix, options):
    prefix = normalize_text(prefix)

    if not prefix:
        return []

    suggestions = []
    seen_ids = set()

    for option in options:
        if option["term"].startswith(prefix):
            if option["vaccine_id"] not in seen_ids:
                suggestions.append(option)
                seen_ids.add(option["vaccine_id"])

    return suggestions

if __name__ == "__main__":
    main()
