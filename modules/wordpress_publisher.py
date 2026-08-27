from fastapi import APIRouter, HTTPException
from config import SUPABASE_URL, SUPABASE_SERVICE_KEY, OPENAI_API_KEY
from supabase import create_client
import httpx
import base64

router = APIRouter(prefix="/wordpress", tags=["WordPress Publisher"])

supabase = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)


@router.post("/publish")
async def publish_to_wordpress(data: dict):
    """
    Publishes content to a WordPress site using the REST API.
    Requires WordPress Application Password for authentication.
    """
    content_id = data.get("content_id")
    wp_url = data.get("wp_url")
    wp_username = data.get("wp_username")
    wp_password = data.get("wp_password")
    publish_status = data.get("status", "draft")  # "draft" or "publish"

    if not content_id or not wp_url or not wp_username or not wp_password:
        raise HTTPException(
            status_code=400,
            detail="content_id, wp_url, wp_username, and wp_password are required",
        )

    # Step 1: Fetch content from Supabase
    result = supabase.table("contents").select("*").eq("id", content_id).single().execute()

    if not result.data:
        raise HTTPException(status_code=404, detail="Content not found")

    content = result.data

    if not content.get("title") or not content.get("content"):
        raise HTTPException(status_code=400, detail="Content has no title or body. Generate content first.")

    # Step 2: Convert markdown headings to HTML
    html_content = markdown_to_html(content["content"])

    # Step 3: Build the WordPress API request
    # Clean the URL — remove trailing slash
    wp_url = wp_url.rstrip("/")
    api_url = f"{wp_url}/wp-json/wp/v2/posts"

    # WordPress uses Basic Auth with Application Passwords
    credentials = base64.b64encode(f"{wp_username}:{wp_password}".encode()).decode()

    headers = {
        "Authorization": f"Basic {credentials}",
        "Content-Type": "application/json",
    }

    post_data = {
        "title": content["title"],
        "content": html_content,
        "status": publish_status,
    }

    # Step 4: Send to WordPress
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(api_url, json=post_data, headers=headers)

            if response.status_code == 201:
                wp_post = response.json()
                return {
                    "success": True,
                    "message": f"Published to WordPress as {publish_status}",
                    "wp_post_id": wp_post.get("id"),
                    "wp_post_url": wp_post.get("link"),
                    "wp_edit_url": f"{wp_url}/wp-admin/post.php?post={wp_post.get('id')}&action=edit",
                }
            elif response.status_code == 401:
                raise HTTPException(
                    status_code=401,
                    detail="WordPress authentication failed. Check your username and application password.",
                )
            elif response.status_code == 403:
                raise HTTPException(
                    status_code=403,
                    detail="Permission denied. Make sure the user has publish permissions.",
                )
            else:
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"WordPress API error: {response.text}",
                )

    except httpx.ConnectError:
        raise HTTPException(
            status_code=502,
            detail=f"Could not connect to {wp_url}. Check the URL is correct and the site is online.",
        )
    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail="WordPress site took too long to respond. Try again.",
        )


@router.post("/test-connection")
async def test_connection(data: dict):
    """
    Tests the WordPress connection without publishing anything.
    Verifies the URL is reachable and credentials are valid.
    """
    wp_url = data.get("wp_url")
    wp_username = data.get("wp_username")
    wp_password = data.get("wp_password")

    if not wp_url or not wp_username or not wp_password:
        raise HTTPException(
            status_code=400,
            detail="wp_url, wp_username, and wp_password are required",
        )

    wp_url = wp_url.rstrip("/")
    api_url = f"{wp_url}/wp-json/wp/v2/users/me"

    credentials = base64.b64encode(f"{wp_username}:{wp_password}".encode()).decode()

    headers = {"Authorization": f"Basic {credentials}"}

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.get(api_url, headers=headers)

            if response.status_code == 200:
                user_data = response.json()
                return {
                    "success": True,
                    "message": "Connection successful",
                    "wp_user": user_data.get("name"),
                    "wp_roles": user_data.get("roles", []),
                }
            elif response.status_code == 401:
                return {
                    "success": False,
                    "message": "Invalid credentials. Check username and application password.",
                }
            else:
                return {
                    "success": False,
                    "message": f"Unexpected response: {response.status_code}",
                }

    except httpx.ConnectError:
        return {
            "success": False,
            "message": f"Could not reach {wp_url}. Check the URL.",
        }


def markdown_to_html(markdown_text: str) -> str:
    """
    Converts basic markdown to HTML for WordPress.
    Handles headings, bold, italic, lists, and paragraphs.
    """
    lines = markdown_text.split("\n")
    html_lines = []
    in_list = False

    for line in lines:
        stripped = line.strip()

        # Headings
        if stripped.startswith("### "):
            if in_list:
                html_lines.append("</ul>")
                in_list = False
            html_lines.append(f"<h3>{stripped[4:]}</h3>")
        elif stripped.startswith("## "):
            if in_list:
                html_lines.append("</ul>")
                in_list = False
            html_lines.append(f"<h2>{stripped[3:]}</h2>")
        elif stripped.startswith("# "):
            if in_list:
                html_lines.append("</ul>")
                in_list = False
            html_lines.append(f"<h1>{stripped[2:]}</h1>")

        # List items
        elif stripped.startswith("- ") or stripped.startswith("* "):
            if not in_list:
                html_lines.append("<ul>")
                in_list = True
            html_lines.append(f"<li>{stripped[2:]}</li>")

        # Empty line = paragraph break
        elif stripped == "":
            if in_list:
                html_lines.append("</ul>")
                in_list = False

        # Regular text = paragraph
        else:
            if in_list:
                html_lines.append("</ul>")
                in_list = False
            # Handle bold and italic
            text = stripped
            # **bold** → <strong>bold</strong>
            while "**" in text:
                text = text.replace("**", "<strong>", 1).replace("**", "</strong>", 1)
            # *italic* → <em>italic</em>
            while "*" in text:
                text = text.replace("*", "<em>", 1).replace("*", "</em>", 1)
            html_lines.append(f"<p>{text}</p>")

    if in_list:
        html_lines.append("</ul>")

    return "\n".join(html_lines)