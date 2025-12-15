import os
import requests
import google.generativeai as genai
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv
from scraper import find_lab_url, scrape_website_text
import xml.etree.ElementTree as ET

# 1. Setup & Config
load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")
genai.configure(api_key=api_key)

app = FastAPI()

# Allow React to talk to Python
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- NEW: AUTO-DETECT WORKING MODEL ---
def get_active_model():
    """Finds a model that actually works for this API key."""
    try:
        # Ask Google what models are available
        for m in genai.list_models():
            if "generateContent" in m.supported_generation_methods:
                # Prefer Flash (Fast) or Pro (Standard)
                if "flash" in m.name.lower():
                    print(f"✅ Using Model: {m.name}")
                    return genai.GenerativeModel(m.name)
                if "pro" in m.name.lower() and "vision" not in m.name.lower():
                    print(f"✅ Using Model: {m.name}")
                    return genai.GenerativeModel(m.name)

        # Fallback if search fails
        print("⚠️ Could not auto-detect. Trying default.")
        return genai.GenerativeModel("models/gemini-1.5-flash")
    except Exception as e:
        print(f"❌ Model Error: {e}")
        # Last resort fallback
        return genai.GenerativeModel("gemini-1.5-flash")


# Initialize the model once
active_model = get_active_model()


# --- TOOL 1: PAPER FETCHER ---
# --- IMPROVED TOOL 1: HYBRID PAPER FETCHER (Semantic Scholar + ArXiv Fallback) ---


def search_arxiv(query: str):
    """Fallback: Searches ArXiv if Semantic Scholar fails."""
    print(f"⚠️ Switching to ArXiv search for: '{query}'...")
    try:
        # ArXiv API format
        safe_query = query.replace(" ", "+")
        url = f"http://export.arxiv.org/api/query?search_query=all:{safe_query}&start=0&max_results=1"
        data = requests.get(url).content

        # Parse XML response
        root = ET.fromstring(data)
        namespace = {"atom": "http://www.w3.org/2005/Atom"}
        entry = root.find("atom:entry", namespace)

        if entry is None:
            return None

        # Extract data
        title = entry.find("atom:title", namespace).text.strip().replace("\n", " ")
        summary = entry.find("atom:summary", namespace).text.strip().replace("\n", " ")
        author = entry.find("atom:author/atom:name", namespace).text

        return {
            "title": title,
            "abstract": summary,
            "authors": [{"name": author}],  # Just get the first author
            "venue": "ArXiv Preprint",
        }
    except Exception as e:
        print(f"❌ ArXiv Error: {e}")
        return None


def get_paper_metadata(query: str):
    # 1. Try Semantic Scholar First
    print(f"🔎 Searching Semantic Scholar for: '{query}'")
    url = "https://api.semanticscholar.org/graph/v1/paper/search"
    params = {"query": query, "limit": 1, "fields": "title,abstract,authors,venue"}

    try:
        response = requests.get(url, params=params, timeout=5)

        # If Rate Limited (429), go to ArXiv immediately
        if response.status_code == 429:
            print("🛑 Semantic Scholar Rate Limit Hit (429).")
            return search_arxiv(query)

        if response.status_code == 200:
            data = response.json()
            if data.get("data"):
                print(f"✅ Found on Semantic Scholar: {data['data'][0]['title']}")
                return data["data"][0]
    except Exception as e:
        print(f"⚠️ Semantic Scholar failed: {e}")

    # 2. Fallback to ArXiv if S.S. failed for other reasons or returned no data
    return search_arxiv(query)


# --- AGENT: THE STRATEGIST ---
def full_analysis_agent(paper_data, lab_text):
    prompt = f"""
    Act as an elite Research Application Consultant. 
    
    SOURCE 1: RESEARCH PAPER
    Title: {paper_data["title"]}
    Abstract: {paper_data.get("abstract", "No abstract found.")}
    
    SOURCE 2: LAB WEBSITE TEXT
    {lab_text}
    
    TASK:
    Generate a clean JSON response with these keys:
    1. "summary": A 2-sentence summary.
    2. "knowledge_domains": List of 3 technical skills required.
    3. "logistics": Extract deadlines/stipends from text.
    4. "email_draft": A personalized cold email.
    
    Return ONLY raw JSON.
    """

    try:
        response = active_model.generate_content(prompt)
        return response.text.replace("```json", "").replace("```", "")
    except Exception as e:
        return f'{{"error": "AI Generation Failed: {str(e)}"}}'


class PaperRequest(BaseModel):
    url_or_title: str


@app.post("/analyze")
async def analyze_paper(request: PaperRequest):
    print(f"Processing: {request.url_or_title}")

    # 1. Fetch Paper
    paper = get_paper_metadata(request.url_or_title)
    if not paper:
        raise HTTPException(404, detail="Paper not found")

    # 2. Scout for Lab (Strict University Mode)
    author_name = paper["authors"][0]["name"] if paper["authors"] else "Unknown"
    venue = paper.get("venue", "") or ""
    if "University" not in venue and "Institute" not in venue:
        venue = ""

    lab_url = find_lab_url(author_name, venue)
    lab_text = scrape_website_text(lab_url)

    # 3. Analyze
    analysis_json = full_analysis_agent(paper, lab_text)

    return {
        "status": "success",
        "scout_data": {"author_target": author_name, "found_lab_url": lab_url},
        "analysis": analysis_json,
    }
