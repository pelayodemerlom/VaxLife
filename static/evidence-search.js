// VAXLIFE 2.0 — EVIDENCE SEARCH

// PSEUDOCODE
// Locate the search input, results container and status message
// Listen for changes in the search input
// Read the current query
// Clear previous results and messages
// If the query is empty, stop
// Send an HTTP request to the Flask API
// Check whether the request succeeded
// Deserialize the JSON response
// Ignore outdated responses
// If no results exist, display an informative message
// Otherwise, create a link for each matching result
// Display the number of matching results
// Handle communication errors


// Locate the HTML elements.

const searchInput = document.getElementById("evidence-query");
const resultsContainer = document.getElementById("evidence-results");
const searchStatus = document.getElementById("evidence-search-status");


// Track the most recent request.

let latestRequest = 0;


// Listen for changes in the search input.

searchInput.addEventListener("input", async function() {

    const requestId = ++latestRequest;

    const query = searchInput.value.trim();

    // Clear previous results and messages.

    resultsContainer.replaceChildren();
    searchStatus.textContent = "";
    searchStatus.className = "";

    // Stop if the query is empty.

    if (query === "") {
        return;
    }

    try {

        // Construct the API URL.

        const url = "/api/evidence-search?q=" + encodeURIComponent(query);

        // Send the request and await the response.

        const response = await fetch(url);

        // Check for HTTP errors.

        if (!response.ok) {
            throw new Error("Search request failed.");
        }

        // Deserialize the JSON response.

        const results = await response.json();

        // Ignore outdated responses.

        if (requestId !== latestRequest) {
            return;
        }

        // Handle searches without matching results.

        if (results.length === 0) {

            searchStatus.className = "search-no-results";

            searchStatus.textContent =
                "No matching results. Try an alternative name or abbreviation.";

            return;
        }

        // Create a link for each matching result.

        for (const result of results) {

            const link = document.createElement("a");

            link.textContent = result.label;
            link.href = result.url;
            link.className = "evidence-result";

            resultsContainer.appendChild(link);
        }

        // Display the number of matching results.

        searchStatus.className = "search-success";

        if (results.length === 1) {
            searchStatus.textContent = "1 matching result";
        } else {
            searchStatus.textContent =
                results.length + " matching results";
        }

    } catch (error) {

        // Ignore errors from outdated requests.

        if (requestId !== latestRequest) {
            return;
        }

        // Display a user-friendly error message.

        searchStatus.className = "search-error";

        searchStatus.textContent =
            "Search is temporarily unavailable. Please try again.";

        console.error(error);
    }

});
