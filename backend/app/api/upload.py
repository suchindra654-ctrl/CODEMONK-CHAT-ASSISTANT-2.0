
from fastapi import APIRouter, UploadFile, File, HTTPException

from pathlib import Path
from datetime import datetime, timezone
import logging

import uuid

from app.database.connection import engine
from app.ingestion.csv_parser import parse_uploaded_csv
from app.services.upload_history import get_uploaded_files, save_uploaded_file
from app.services.vector_store import index_uploaded_document


logger = logging.getLogger(__name__)

# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

router = APIRouter(
    prefix="/api",
    tags=["File Upload"]
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]

UPLOAD_DIR = PROJECT_ROOT / "data" / "uploads"

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_EXTENSIONS = {
    ".csv",
    ".pdf",
    ".docx",
    ".txt"
}

MAX_FILE_SIZE = 20 * 1024 * 1024


@router.get("/uploads")
def list_uploaded_files():
    return {"uploads": get_uploaded_files()}


# --------------------------------------------------
# FILE UPLOAD ENDPOINT
# --------------------------------------------------

@router.post("/upload")
async def upload_file(file: UploadFile = File(...)):

    if not file.filename:
        raise HTTPException(
            status_code=400,
            detail="No filename provided."
        )

    extension = Path(file.filename).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Only CSV, PDF, DOCX and TXT files are supported."
        )

    content = await file.read(MAX_FILE_SIZE + 1)

    if not content:
        raise HTTPException(
            status_code=400,
            detail="Uploaded file is empty."
        )

    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="Maximum file size is 20 MB."
        )

    # Generate a unique stored filename
    stored_name = f"{uuid.uuid4().hex}{extension}"

    file_path = UPLOAD_DIR / stored_name

    try:
        dataframe = None
        table_name = None

        if extension == ".csv":
            try:
                table_name, dataframe = parse_uploaded_csv(
                    file.filename,
                    content
                )
            except ValueError as exc:
                raise HTTPException(
                    status_code=400,
                    detail=str(exc)
                ) from exc

        # Save uploaded file
        file_path.write_bytes(content)

        response = {
            "status": "uploaded",
            "original_filename": file.filename,
            "stored_filename": stored_name,
            "file_type": extension.lstrip("."),
            "size_bytes": len(content),
            "uploaded_at": datetime.now(
                timezone.utc
            ).isoformat()
        }

        # ------------------------------------------
        # CSV INGESTION INTO SQLITE
        # ------------------------------------------

        if extension == ".csv":
            with engine.begin() as connection:
                dataframe.to_sql(
                    table_name,
                    connection,
                    if_exists="replace",
                    index=False
                )

            response["database_status"] = "ingested"
            response["database_table"] = table_name
            response["rows_imported"] = len(dataframe)

        # ------------------------------------------
        # DOCUMENT INGESTION INTO CHROMADB
        # ------------------------------------------

        elif extension in {".pdf", ".docx", ".txt"}:

            document_result = index_uploaded_document(
                file_path=file_path,
                original_filename=file.filename,
                document_key=stored_name
            )

            response["document_status"] = "indexed"

            response["document_family"] = (
                document_result["document_family"]
            )

            response["document_date"] = (
                document_result["document_date"]
            )

            response["indexed_chunks"] = (
                document_result["indexed_chunks"]
            )

            response["collection_count"] = (
                document_result["collection_count"]
            )

        save_uploaded_file(response)
        return response

    except HTTPException:
        if file_path.exists():
            file_path.unlink()
        raise

    except ValueError as exc:
        if file_path.exists():
            file_path.unlink()
        raise HTTPException(
            status_code=400,
            detail=str(exc)
        ) from exc

    except Exception:
        logger.exception("Upload or ingestion failed")

        if file_path.exists():
            file_path.unlink()

        raise HTTPException(
            status_code=500,
            detail="File upload or ingestion failed."
        )

    finally:
        await file.close()
