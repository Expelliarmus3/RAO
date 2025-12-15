import requests
from bs4 import BeautifulSoup
from duckduckgo_search import DDGS
import time

# List of domains to ignore (Social Media / Video sites)
BLACKLIST_DOMAINS = [
    "youtube.com",
    "facebook.com",
    "instagram.com",
    "twitter.com",
    "linkedin.com",
    "tiktok.com",
    "pinterest.com",
]


# backend/scraper.py (Update these functions)


def is_valid_url(url):
    """
    Strictly validates if the URL belongs to an academic or research institution.
    """
    if not url:
        return False

    # 1. Must contain academic keywords or domains
    academic_signals = [
        ".edu",
        ".ac.",
        ".org",
        "university",
        "institute",
        "lab",
        "research",
        "faculty",
        "prof",
    ]
    if not any(signal in url.lower() for signal in academic_signals):
        return False

    # 2. explicit BLACKLIST (Social Media + Spam)
    blacklist = [
        "youtube",
        "facebook",
        "twitter",
        "linkedin",
        "instagram",
        "tiktok",
        "pinterest",
        "reddit",
        "quora",
        "xnxx",
        "porn",
        "xxx",
        "game",
        "casino",
    ]
    for bad_word in blacklist:
        if bad_word in url.lower():
            return False

    return True


def find_lab_url(professor_name, university_name=""):
    """Searches for the professor's lab, ensuring academic context."""
    if not university_name:
        university_name = ""

    # Clean the name (remove conference names which confuse the AI)
    ignore_terms = ["AAAI", "CVPR", "NeurIPS", "ICML", "Conference"]
    for term in ignore_terms:
        university_name = university_name.replace(term, "")

    print(f"🕵️ Scout is searching for: {professor_name} {university_name}...")

    queries = [
        f"{professor_name} {university_name} official research lab .edu",
        f"{professor_name} computer science faculty profile",
        f"{professor_name} university homepage",
    ]

    ddgs = DDGS()

    for query in queries:
        try:
            results = ddgs.text(query, max_results=4)
            if not results:
                continue

            for result in results:
                url = result["href"]
                if is_valid_url(url):
                    print(f"✅ Found Academic URL: {url}")
                    return url
                else:
                    print(f"❌ blocked non-academic: {url}")

        except Exception as e:
            print(f"Search error: {e}")
            time.sleep(1)

    print("⚠️ No valid academic URL found.")
    return None


# Tool 2: The Scraper (Stays the same, just robust headers)
def scrape_website_text(url):
    """Scrapes visible text from a given URL."""
    if not url:
        return "No URL found to scrape."

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36"
    }

    try:
        print(f"🕷️ Scraping: {url}...")
        response = requests.get(url, headers=headers, timeout=10)

        if response.status_code != 200:
            return f"Failed to load page. Status: {response.status_code}"

        soup = BeautifulSoup(response.text, "html.parser")

        # Kill all script and style elements
        for script in soup(["script", "style", "nav", "footer"]):
            script.extract()

        text = soup.get_text()

        # Clean up whitespace
        lines = (line.strip() for line in text.splitlines())
        chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
        clean_text = "\n".join(chunk for chunk in chunks if chunk)

        return clean_text[:8000]  # Increased limit slightly

    except Exception as e:
        return f"Scraping error: {e}"
