from fastapi import APIRouter, HTTPException
from config import SUPABASE_URL, SUPABASE_SERVICE_KEY, OPENAI_API_KEY
from supabase import create_client
from openai import OpenAI
import json

router = APIRouter(prefix="/keywords", tags=["Keywords"])

supabase = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)
openai_client = OpenAI(api_key=OPENAI_API_KEY)


@router.post("/research")
async def research_keyword(data: dict):
    """
    Takes a keyword and website_id, uses AI to generate
    keyword research data, and saves it to Supabase.
    """
    keyword = data.get("keyword")
    website_id = data.get("website_id")
    user_id = data.get("user_id")

    if not keyword or not website_id or not user_id:
        raise HTTPException(status_code=400, detail="keyword, website_id, and user_id are required")

    # Use OpenAI to generate keyword research data
    prompt = f"""You are an SEO keyword research expert. Analyze the keyword: "{keyword}"

Return a JSON object with exactly this structure (no extra text, just JSON):
{{
    "search_volume": <estimated monthly search volume as integer>,
    "difficulty": <SEO difficulty score 1-100 as integer>,
    "cpc": <estimated cost per click as float, e.g. 2.50>,
    "search_intent": "<one of: informational, commercial, transactional, navigational>",
    "related_keywords": ["keyword1", "keyword2", "keyword3", "keyword4", "keyword5"]
}}

Base your estimates on real SEO knowledge. Be realistic with the numbers."""

    try:
        response = openai_client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=500,
            temperature=0.3,
        )

        result_text = response.choices[0].message.content.strip()

        # Clean the response — remove markdown code blocks if present
        if result_text.startswith("```"):
            result_text = result_text.split("\n", 1)[1]
            result_text = result_text.rsplit("```", 1)[0]

        keyword_data = json.loads(result_text)

        # Save to Supabase keywords table
        insert_data = {
            "website_id": website_id,
            "user_id": user_id,
            "keyword": keyword,
            "search_volume": keyword_data["search_volume"],
            "difficulty": keyword_data["difficulty"],
            "cpc": keyword_data["cpc"],
            "search_intent": keyword_data["search_intent"],
            "related_keywords": keyword_data["related_keywords"],
        }

        result = supabase.table("keywords").insert(insert_data).execute()

        return {
            "success": True,
            "keyword": keyword,
            "data": keyword_data,
            "saved": result.data,
        }

    except json.JSONDecodeError:
        raise HTTPException(status_code=500, detail="AI returned invalid JSON. Try again.")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/list/{website_id}")
async def list_keywords(website_id: str):
    """Fetch all keywords for a website from Supabase."""
    result = supabase.table("keywords").select("*").eq("website_id", website_id).order("search_volume", desc=True).execute()
    return {"keywords": result.data}


@router.delete("/{keyword_id}")
async def delete_keyword(keyword_id: str):
    """Delete a keyword by ID."""
    result = supabase.table("keywords").delete().eq("id", keyword_id).execute()
    return {"success": True, "deleted": result.data}