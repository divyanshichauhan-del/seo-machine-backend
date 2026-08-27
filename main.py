from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from modules.keyword_research import router as keyword_router
from modules.competitor_analyzer import router as competitor_router
from modules.content_generator import router as content_router
from modules.wordpress_publisher import router as wordpress_router

app = FastAPI(title="SEO Machine Backend", version="1.0.0")

# Allow your Next.js frontend to call this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "https://your-vercel-url.vercel.app", "https://seo-content-generator-dusky.vercel.app", "https://seo-machine-backend.onrender.com" ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(keyword_router)
app.include_router(competitor_router)
app.include_router(content_router)
app.include_router(wordpress_router)

@app.get("/")
def root():
    return {"message": "SEO Machine Backend is running"}

@app.get("/health")
def health():
    return {"status": "ok"}