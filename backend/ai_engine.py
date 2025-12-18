import os
import time
import json
import re
import requests
import xml.etree.ElementTree as ET
from bs4 import BeautifulSoup
from duckduckgo_search import DDGS
import google.generativeai as genai
from dotenv import load_dotenv

# Load Env
load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")

if api_key:
    genai.configure(api_key=api_key)
else:
    print("⚠️  WARNING: GEMINI_API_KEY not found in .env")


# --- MODEL SETUP ---
def get_active_model():
    """Finds a working Gemini model dynamically."""
    try:
        if not api_key:
            return None

        print("🔄 Detecting available Gemini models...")
        # 1. Ask Google what models you have access to
        for m in genai.list_models():
            if "generateContent" in m.supported_generation_methods:
                # Prefer Flash (Faster/Cheaper)
                if "flash" in m.name.lower():
                    print(f"✅ Found & Using Model: {m.name}")
                    return genai.GenerativeModel(m.name)

        # 2. If no Flash, look for Pro
        for m in genai.list_models():
            if "generateContent" in m.supported_generation_methods:
                if "pro" in m.name.lower():
                    print(f"✅ Found & Using Model: {m.name}")
                    return genai.GenerativeModel(m.name)

        # 3. Fallback defaults if auto-detection fails
        print(
            "⚠️ Auto-detect returned nothing specific. Trying generic 'gemini-1.5-flash'..."
        )
        return genai.GenerativeModel("gemini-1.5-flash")

    except Exception as e:
        print(f"❌ Model Discovery Error: {e}")
        # Last resort fallback
        return genai.GenerativeModel("gemini-pro")


active_model = get_active_model()


# --- UTILS ---
def clean_json_text(text):
    """Clean markdown and extra text from AI response to extract valid JSON."""
    try:
        # Remove markdown code blocks
        text = text.replace("```json", "").replace("```", "").strip()

        # Sometimes AI adds text before/after the JSON, try to find the first { and last }
        start = text.find("{")
        end = text.rfind("}") + 1
        if start != -1 and end != -1:
            text = text[start:end]

        return text
    except Exception:
        return text


def is_valid_url(url):
    if not url:
        return False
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
    blacklist = ["youtube", "facebook", "twitter", "linkedin", "instagram", "tiktok"]
    for bad_word in blacklist:
        if bad_word in url.lower():
            return False
    return True


def scrape_website_text(url):
    if not url:
        return "No lab website found."
    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        print(f"🕷️ Scraping: {url}")
        response = requests.get(url, headers=headers, timeout=8)
        if response.status_code != 200:
            return f"Error: {response.status_code}"
        soup = BeautifulSoup(response.text, "html.parser")
        for script in soup(["script", "style", "nav", "footer"]):
            script.extract()
        text = soup.get_text()
        return " ".join(text.split())[:8000]
    except Exception as e:
        print(f"⚠️ Scraping Failed: {e}")
        return "Could not access lab website."


def find_lab_url(professor_name, venue=""):
    """Finds the professor's lab website."""
    query = f"{professor_name} {venue} research lab official website"
    print(f"🔎 Scouting Lab for: {query}")
    ddgs = DDGS()
    try:
        results = ddgs.text(query, max_results=3)
        if results:
            for res in results:
                if is_valid_url(res["href"]):
                    return res["href"]
    except Exception as e:
        print(f"⚠️ Search Failed: {e}")
    return None


# --- PAPER FETCHING ---
def get_paper_metadata(query):
    print(f"📄 Fetching Paper Metadata for: {query}")

    # 1. Try Semantic Scholar
    try:
        url = "https://api.semanticscholar.org/graph/v1/paper/search"
        params = {"query": query, "limit": 1, "fields": "title,abstract,authors,venue"}
        res = requests.get(url, params=params, timeout=5)
        if res.status_code == 200 and res.json().get("data"):
            return res.json()["data"][0]
    except Exception:
        pass

    # 2. Fallback to ArXiv
    try:
        safe_query = query.replace(" ", "+")
        url = f"http://export.arxiv.org/api/query?search_query=all:{safe_query}&start=0&max_results=1"
        data = requests.get(url).content
        root = ET.fromstring(data)
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        entry = root.find("atom:entry", ns)
        if entry:
            return {
                "title": entry.find("atom:title", ns).text.strip(),
                "abstract": entry.find("atom:summary", ns).text.strip(),
                "authors": [{"name": entry.find("atom:author/atom:name", ns).text}],
                "venue": "ArXiv",
            }
    except Exception:
        pass

    return None


# --- AGENT ---
def generate_application_agent(
    paper_data, lab_text, student_name, student_college, student_qual
):
    if not active_model:
        print("❌ No Active Model Detected")
        return None

    print("🤖 AI Agent Generating Application...")

    prompt = f"""
    Act as a Research Consultant.
    
    PAPER: {paper_data.get("title")}
    ABSTRACT: {paper_data.get("abstract")}
    LAB CONTEXT: {lab_text}
    STUDENT: {student_name}, {student_qual} at {student_college}
    
    OUTPUT JSON ONLY (No Markdown):
    {{
        "summary": "2 sentence paper summary",
        "skills": ["Skill1", "Skill2", "Skill3"],
        "citation_score": "Impact level (e.g. High, Medium)",
        "professor": "Professor Name",
        "vacancies": "Potential Role",
        "application": "Cold email text"
    }}
    """

    # Helper to return a safe fallback object
    def return_fallback(error_msg):
        return {
            "summary": "AI Analysis failed to generate a summary.",
            "skills": ["Manual Review Required"],
            "citation_score": "Unknown",
            "professor": paper_data.get("authors", [{"name": "Unknown"}])[0]["name"],
            "vacancies": "Research Assistant",
            "application": f"Could not generate email draft due to AI error: {error_msg}",
        }

    try:
        # FORCE JSON OUTPUT
        res = active_model.generate_content(
            prompt, generation_config={"response_mime_type": "application/json"}
        )
        return json.loads(res.text)
    except Exception as e:
        print(f"❌ AI Generation Error: {e}")
        # Try cleaning manually if strict JSON mode failed
        try:
            res = active_model.generate_content(prompt)
            text = clean_json_text(res.text)
            return json.loads(text)
        except Exception as e2:
            print(f"❌ Manual Parse also failed: {e2}")
            return return_fallback(str(e))
