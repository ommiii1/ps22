"""
Academic Integrity Analyzer — FastAPI Backend
Main API server with /analyze endpoint.
"""

import os
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware

from backend.extractor import pdf_to_clean_text
from backend.chunker import chunk_text
from backend.stylometry import extract_features_batch
from backend.analyzer import full_analysis

app = FastAPI(
    title="Academic Integrity Analyzer",
    description="Detect invisible plagiarism through stylometric analysis",
    version="1.0.0",
)

# ── CORS ──
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Serve frontend static files ──
FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "frontend")
if os.path.isdir(FRONTEND_DIR):
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


@app.get("/")
async def serve_frontend():
    """Serve the main frontend page."""
    index_path = os.path.join(FRONTEND_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"message": "Academic Integrity Analyzer API is running. POST a PDF to /analyze"}


@app.post("/analyze")
async def analyze_document(file: UploadFile = File(...)):
    """
    Analyze an uploaded PDF for writing style consistency.
    
    Returns:
    - integrity_score: 0-100 percentage
    - similarity_matrix: NxN cosine similarity between chunks
    - suspicious_sections: flagged sections with explanations
    - ai_detection: heuristic AI-generation detection
    - feature_trends: stylometric features across chunks
    - chunks: individual chunk data with features
    """
    # Validate file type
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    # Read file
    try:
        pdf_bytes = await file.read()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error reading file: {str(e)}")

    if len(pdf_bytes) == 0:
        raise HTTPException(status_code=400, detail="Empty file uploaded.")

    if len(pdf_bytes) > 50 * 1024 * 1024:  # 50MB limit
        raise HTTPException(status_code=400, detail="File too large. Maximum 50MB.")

    # ── Pipeline ──
    try:
        # Step 1: Extract and clean text
        clean_text = pdf_to_clean_text(pdf_bytes)

        if len(clean_text.split()) < 50:
            raise HTTPException(
                status_code=400,
                detail="Document has too little text for meaningful analysis (need at least 50 words)."
            )

        # Step 2: Chunk the text
        chunks = chunk_text(clean_text)

        if len(chunks) < 2:
            raise HTTPException(
                status_code=400,
                detail="Document produced fewer than 2 chunks. Need more text for style comparison."
            )

        # Step 3: Extract stylometric features
        chunks = extract_features_batch(chunks)

        # Step 4: Run full analysis
        results = full_analysis(chunks)

        # Add metadata
        results["filename"] = file.filename
        results["total_words"] = len(clean_text.split())
        results["total_chars"] = len(clean_text)

        return results

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Analysis failed: {str(e)}")


@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "Academic Integrity Analyzer"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
