from fastapi import APIRouter, HTTPException
from config import SUPABASE_URL, SUPABASE_SERVICE_KEY, OPENAI_API_KEY
from supabase import create_client
from openai import OpenAI
import requests
from bs4 import BeautifulSoup
import json

router = APIRouter(prefix="/competitors", tags=["Competitors"])

supabase = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)
openai_client = OpenAI(api_key=OPENAI_API_KEY)


def scrape_page(url: str) -> dict:
    """
    Fetches a webpage and extracts SEO-relevant data:
    title, word count, headings, meta description.
    """
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        }
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")

        # Extract title
        title = soup.title.string.strip() if soup.title and soup.title.string else None

        # Remove script and style tags before counting words
        for tag in soup(["script", "style", "nav", "footer", "header"]):
            tag.decompose()

        # Get visible text and count words
        text = soup.get_text(separator=" ", strip=True)
        words = text.split()
        word_count = len(words)

        # Count headings
        headings = {
            "h1": len(soup.find_all("h1")),
            "h2": len(soup.find_all("h2")),
            "h3": len(soup.find_all("h3")),
        }

        # Get meta description
        meta_desc = None
        meta_tag = soup.find("meta", attrs={"name": "description"})
        if meta_tag and meta_tag.get("content"):
            meta_desc = meta_tag["content"]

        return {
            "title": title,
            "word_count": word_count,
            "headings": headings,
            "meta_description": meta_desc,
            "success": True,
        }

    except Exception as e:
        return {
            "title": None,
            "word_count": 0,
            "headings": {"h1": 0, "h2": 0, "h3": 0},
            "meta_description": None,
            "success": False,
            "error": str(e),
        }


def calculate_seo_score(page_data: dict) -> int:
    """
    Calculates a basic SEO score (0-100) based on scraped data.
    """
    score = 40  # base score

    wc = page_data["word_count"]
    if wc >= 2000:
        score += 15
    elif wc >= 1000:
        score += 10
    elif wc >= 500:
        score += 5

    h = page_data["headings"]
    if h["h1"] == 1:
        score += 10
    if h["h2"] >= 2:
        score += 10
    if h["h3"] >= 1:
        score += 5

    if page_data["title"]:
        score += 10
    if page_data["meta_description"]:
        score += 10

    return min(score, 100)


@router.post("/analyze")
async def analyze_competitor(data: dict):
    """
    Takes a competitor URL, scrapes it, calculates SEO score,
    estimates domain authority via AI, and saves to Supabase.
    """
    url = data.get("url")
    keyword_id = data.get("keyword_id")
    website_id = data.get("website_id")
    user_id = data.get("user_id")

    if not url or not keyword_id or not website_id or not user_id:
        raise HTTPException(
            status_code=400,
            detail="url, keyword_id, website_id, and user_id are required",
        )

    # Step 1: Scrape the page
    page_data = scrape_page(url)

    # Step 2: Calculate SEO score
    seo_score = calculate_seo_score(page_data)

    # Step 3: Use AI to estimate domain authority
    da_prompt = f"""You are an SEO expert. Estimate the Domain Authority (1-100) for this website URL: {url}

Consider the domain's likely age, backlink profile, content quality, and brand recognition.
Return ONLY a single integer number, nothing else."""

    try:
        da_response = openai_client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": da_prompt}],
            max_tokens=10,
            temperature=0.3,
        )
        domain_authority = int(da_response.choices[0].message.content.strip())
        domain_authority = max(1, min(100, domain_authority))
    except Exception:
        domain_authority = 50  # fallback if AI fails

    # Step 4: Save to Supabase
    insert_data = {
        "website_id": website_id,
        "keyword_id": keyword_id,
        "user_id": user_id,
        "url": url,
        "title": page_data["title"],
        "word_count": page_data["word_count"],
        "seo_score": seo_score,
        "domain_authority": domain_authority,
    }

    result = supabase.table("competitors").insert(insert_data).execute()

    return {
        "success": True,
        "url": url,
        "page_data": page_data,
        "seo_score": seo_score,
        "domain_authority": domain_authority,
        "saved": result.data,
    }


@router.post("/analyze-bulk")
async def analyze_bulk(data: dict):
    """
    Analyze multiple competitor URLs at once.
    Takes a list of URLs and processes each one.
    """
    urls = data.get("urls", [])
    keyword_id = data.get("keyword_id")
    website_id = data.get("website_id")
    user_id = data.get("user_id")

    if not urls or not keyword_id or not website_id or not user_id:
        raise HTTPException(
            status_code=400,
            detail="urls, keyword_id, website_id, and user_id are required",
        )

    results = []
    for url in urls:
        try:
            result = await analyze_competitor({
                "url": url,
                "keyword_id": keyword_id,
                "website_id": website_id,
                "user_id": user_id,
            })
            results.append(result)
        except Exception as e:
            results.append({"url": url, "success": False, "error": str(e)})

    return {
        "success": True,
        "total": len(urls),
        "analyzed": len([r for r in results if r.get("success")]),
        "results": results,
    }


@router.get("/list/{website_id}")
async def list_competitors(website_id: str):
    """Fetch all competitors for a website."""
    result = (
        supabase.table("competitors")
        .select("*")
        .eq("website_id", website_id)
        .order("seo_score", desc=True)
        .execute()
    )
    return {"competitors": result.data}