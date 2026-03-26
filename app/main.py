from fastapi import FastAPI, UploadFile, File
from fastapi.responses import JSONResponse
from typing import List
import asyncio
import base64

from app.extractor import analyze_document

app = FastAPI(title="Azure Document Extractor")


async def process_file(file: UploadFile) -> dict:
    content = await file.read()
    result = await asyncio.get_event_loop().run_in_executor(
        None, analyze_document, content, file.filename
    )
    dumped = result.model_dump()
    # Attach base64 PDF so frontend can render pages for citation highlighting
    dumped["pdf_base64"] = base64.b64encode(content).decode("utf-8")
    return dumped


@app.post("/extract")
async def extract_documents(files: List[UploadFile] = File(...)):
    """
    Upload multiple PDFs — processes them concurrently.
    Returns extracted key-value data for all files.
    Both viewing in UI and downloading JSON/CSV use this single endpoint.
    """
    tasks = [process_file(file) for file in files]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    documents = []
    errors = []

    for i, result in enumerate(results):
        if isinstance(result, Exception):
            errors.append({
                "file": files[i].filename,
                "error": str(result)
            })
        else:
            documents.append(result)

    return JSONResponse(content={
        "total_files": len(files),
        "successful": len(documents),
        "failed": len(errors),
        "errors": errors,
        "documents": documents
    })