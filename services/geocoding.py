import json
import re
import time

from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError


_last_request_time = 0

USER_AGENT = "MineWatchAI/1.0 (student project)"

# Generic dataset labels that do not identify actual locations
GENERIC_PATTERN = re.compile(
    r"^(india|america|brazil|africa|asia|site|"
    r"mining[\s_-]*site)[\s_-]*\d+$",
    re.IGNORECASE
)

# Words that describe a mining location but are not place names
REMOVE_WORDS = {
    "coalfield",
    "coal",
    "mine",
    "mines",
    "mining",
    "site",
    "area",
    "project",
    "block",
    "region"
}


def clean_site_name(site_name):
    """Remove descriptive mining-related words."""

    words = re.findall(r"[a-zA-Z]+", site_name)

    useful_words = [
        word for word in words
        if word.lower() not in REMOVE_WORDS
    ]

    return " ".join(useful_words)


def search_location(query):

    global _last_request_time

    elapsed = time.time() - _last_request_time

    if elapsed < 1.1:
        time.sleep(1.1 - elapsed)

    params = urlencode({
        "q": query,
        "format": "jsonv2",
        "limit": 1,
        "addressdetails": 1
    })

    url = (
        "https://nominatim.openstreetmap.org/search?"
        + params
    )

    request = Request(
        url,
        headers={
            "User-Agent": USER_AGENT
        }
    )

    with urlopen(request, timeout=15) as response:

        results = json.loads(
            response.read().decode("utf-8")
        )

    _last_request_time = time.time()

    if not results:
        return None

    return results[0]


def get_coordinates(site_name, location):

    if not site_name or not location:
        return None, None

    site_name = str(site_name).strip()
    location = str(location).strip()

    if not site_name or not location:
        return None, None

    # Reject generic dataset labels such as India_03
    if GENERIC_PATTERN.match(site_name):
        print(f"Skipping generic site label: {site_name}")
        return None, None

    cleaned_name = clean_site_name(site_name)

    if not cleaned_name:
        return None, None

    # Try multiple search formats
    queries = [
        f"{site_name}, {location}",
        f"{cleaned_name}, {location}"
    ]

    # Remove duplicate queries
    queries = list(dict.fromkeys(queries))

    for query in queries:

        try:

            print(f"Geocoding search: {query}")

            result = search_location(query)

            if not result:
                continue

            display_name = result.get(
                "display_name", ""
            ).lower()

            # Validate that the result matches the actual site name
            meaningful_words = [
                word.lower()
                for word in re.findall(
                    r"[a-zA-Z]{4,}",
                    cleaned_name
                )
            ]

            if not any(
                word in display_name
                for word in meaningful_words
            ):
                print("Rejected unrelated search result.")
                continue

            latitude = float(result["lat"])
            longitude = float(result["lon"])

            # Validate coordinate ranges
            if not (-90 <= latitude <= 90):
                continue

            if not (-180 <= longitude <= 180):
                continue

            print(
                f"Location found: {latitude}, {longitude}"
            )

            return latitude, longitude

        except HTTPError as error:

            print(
                f"Nominatim HTTP error: {error.code}"
            )

        except URLError as error:

            print(
                f"Network error: {error}"
            )

        except Exception as error:

            print(
                f"Geocoding error: {error}"
            )

    print(
        f"Coordinates not found for: {site_name}"
    )

    return None, None
