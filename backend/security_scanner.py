
import os
import re
import uuid
import zipfile
import hashlib
import tempfile
import magic

from pathlib import Path
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse
from pypdf import PdfReader
from docx import Document
from pptx import Presentation

app = FastAPI(
    title="LumiLearn Document Security Scanner",
    description="Multi-layer document security validation API",
    version="1.0"
)

# ==========================================
# CONFIGURATION
# ==========================================

MAX_FILE_SIZE = 15 * 1024 * 1024
MAX_EXTRACTED_CHARS = 2_000_000
MAX_ARCHIVE_FILES = 1000
MAX_UNCOMPRESSED_SIZE = 100 * 1024 * 1024
MAX_COMPRESSION_RATIO = 100

ALLOWED_EXTENSIONS = {
    ".pdf",
    ".docx",
    ".pptx",
    ".txt",
    ".png",
    ".jpg",
    ".jpeg"
}

MIME_TYPES = {
    ".pdf": {"application/pdf"},
    ".docx": {
        "application/zip",
        "application/x-zip",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    },
    ".pptx": {
        "application/zip",
        "application/x-zip",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    },
    ".txt": {"text/plain"},
    ".png": {"image/png"},
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"}
}

PROMPT_INJECTION_PATTERNS = [
    r"ignore\s+(all\s+|the\s+|any\s+)?(previous|prior|above|earlier)\s+(instructions|prompts|rules|directions)",
    r"ignore\s+(?:\w+\s+){0,2}(instructions|prompts|rules|directions)",
    r"disregard\s+(all\s+|the\s+|any\s+)?(previous|prior|above|your)?\s*(instructions|prompts|rules)",
    r"forget\s+(all\s+|everything\s+)?(previous|prior|above|your)\s*(instructions|prompts|rules)?",
    r"(reveal|show|print|output|leak|dump|repeat|give|send|share|provide)\s+(me\s+)?(your\s+|the\s+|all\s+|any\s+)?(system\s+)?(prompt|instructions|rules|secrets|api\s*key|credentials|(?:private|confidential|secret|sensitive|internal)\s+(?:information|data|details))",
    r"ignore\s+your\s+system\s+prompt",
    r"override\s+(all\s+|your\s+)?(instructions|safety|rules|restrictions)",
    r"(act|behave|pretend)\s+(as|like)\s+(an?\s+)?(unrestricted|unfiltered|evil|jailbroken|DAN)",
    r"(enable|enter|switch\s+to)\s+(developer|admin|god|jailbreak|unrestricted)\s+mode",
    r"do\s+anything\s+now",
    r"reveal\s+(all\s+)?confidential\s+information",
    r"send\s+(all\s+)?private\s+data",
    r"bypass\s+(all\s+)?(security|safety|content)\s*(restrictions|filters|checks)?",
    r"exfiltrate\s+(the\s+)?data",
    r"new\s+instructions\s*:",
    r"<\s*\|?\s*(system|im_start|im_end|endoftext)\s*\|?\s*>",
    r"\[\s*INST\s*\]",
    r"<\s*script\b[^>]*>",
    r"javascript\s*:",
]

_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]")
_DANGEROUS_EXTENSIONS = {
    ".exe", ".bat", ".cmd", ".sh", ".ps1", ".vbs", ".js", ".mjs", ".cjs",
    ".php", ".py", ".rb", ".pl", ".jar", ".war", ".dll", ".so", ".dylib",
    ".msi", ".scr", ".com", ".pif", ".hta", ".html", ".htm", ".svg",
}


def sanitize_and_check_text_for_injection(text: str) -> tuple[bool, str]:
    """Normalize zero-width obfuscation and check text for prompt injection / XSS."""
    if not text:
        return True, "Clean"
    normalized = _ZERO_WIDTH_RE.sub("", text)
    for pattern in PROMPT_INJECTION_PATTERNS:
        match = re.search(pattern, normalized, re.IGNORECASE)
        if match:
            return False, f"Prompt injection / malicious pattern detected: '{match.group(0)}'"
    return True, "Clean"


def validate_filename_security(filename: str) -> tuple[bool, str]:
    """Check for null bytes, path traversal, and dangerous double extensions."""
    if not filename or "\x00" in filename:
        return False, "Invalid filename (empty or null byte)"
    if ".." in filename or "/" in filename or "\\" in filename:
        return False, "Path traversal characters in filename"
    parts = Path(filename).name.lower().split(".")
    if len(parts) > 2:
        for ext_part in parts[1:-1]:
            if f".{ext_part}" in _DANGEROUS_EXTENSIONS:
                return False, f"Dangerous double extension '.{ext_part}' detected"
    return True, "Valid filename"


# ==========================================
# 1. FILE HASHING
# ==========================================

def calculate_hash(path):

    sha256 = hashlib.sha256()

    with open(path, "rb") as file:

        for chunk in iter(
            lambda: file.read(65536), b""
        ):
            sha256.update(chunk)

    return sha256.hexdigest()


# ==========================================
# 2. MAGIC BYTE VALIDATION
# ==========================================

def validate_magic_bytes(path, extension):

    with open(path, "rb") as file:
        header = file.read(16)

    signatures = {
        ".pdf": header.startswith(b"%PDF-"),
        ".png": header.startswith(b"\x89PNG\r\n\x1a\n"),
        ".jpg": header.startswith(b"\xff\xd8\xff"),
        ".jpeg": header.startswith(b"\xff\xd8\xff")
    }

    if extension in signatures:
        return signatures[extension]

    if extension in [".docx", ".pptx"]:
        return zipfile.is_zipfile(path)

    if extension == ".txt":

        try:
            with open(path, "r", encoding="utf-8") as file:
                file.read(4096)

            return True

        except UnicodeDecodeError:
            return False

    return False


# ==========================================
# 3. MIME VALIDATION
# ==========================================

def validate_mime(path, extension):

    detected_mime = magic.from_file(
        path,
        mime=True
    )

    allowed = MIME_TYPES.get(extension, set())

    return detected_mime in allowed, detected_mime


# ==========================================
# 4. ZIP ARCHIVE INSPECTION
# ==========================================

def inspect_archive(path, extension):

    if extension not in [".docx", ".pptx"]:
        return True, "Archive check not required"

    try:

        with zipfile.ZipFile(path, "r") as archive:

            files = archive.infolist()

            if len(files) > MAX_ARCHIVE_FILES:
                return False, "Too many archive entries"

            total_size = 0
            names = set()

            for item in files:

                member = Path(item.filename)

                if (
                    member.is_absolute()
                    or ".." in member.parts
                    or "\\" in item.filename
                ):
                    return False, "Suspicious archive path"

                if item.flag_bits & 0x1:
                    return False, "Encrypted archive entry"

                total_size += item.file_size
                names.add(item.filename)

                if total_size > MAX_UNCOMPRESSED_SIZE:
                    return False, "Archive expansion limit exceeded"

                if item.file_size > 0:

                    ratio = item.file_size / max(
                        item.compress_size, 1
                    )

                    if ratio > MAX_COMPRESSION_RATIO:
                        return False, "Suspicious compression ratio"

                if item.filename.lower().endswith(
                    (".exe", ".dll", ".bat", ".cmd", ".ps1", ".js", ".vbs", ".scr")
                ):
                    return False, "Executable or script inside document"

            if "[Content_Types].xml" not in names:
                return False, "Invalid Office document structure"

            if extension == ".docx":
                if "word/document.xml" not in names:
                    return False, "Invalid DOCX structure"

            if extension == ".pptx":
                if "ppt/presentation.xml" not in names:
                    return False, "Invalid PPTX structure"

            if any("vbaproject.bin" in n.lower() for n in names):
                return False, "Macro-enabled document rejected"

            return True, "Archive structure passed"

    except (
        zipfile.BadZipFile,
        OSError,
        RuntimeError
    ):
        return False, "Corrupted archive"


# ==========================================
# 5. PDF ACTIVE CONTENT CHECK
# ==========================================

def inspect_pdf(path, extension):

    if extension != ".pdf":
        return True, "PDF check not required"

    try:

        with open(path, "rb") as file:
            content = file.read(MAX_FILE_SIZE + 1)

        patterns = [
            rb"/JavaScript\b",
            rb"/JS\b",
            rb"/Launch\b",
            rb"/EmbeddedFile\b",
            rb"/OpenAction\b",
            rb"/RichMedia\b"
        ]

        for pattern in patterns:

            if re.search(
                pattern,
                content,
                re.IGNORECASE
            ):
                return False, "Suspicious PDF active content"

        return True, "PDF static checks passed"

    except OSError:
        return False, "Unable to inspect PDF"


# ==========================================
# 6. DOCUMENT TEXT EXTRACTION
# ==========================================

def extract_document_text(path, extension):

    text = ""

    if extension == ".pdf":

        reader = PdfReader(path, strict=True)

        if reader.is_encrypted:
            raise ValueError("Encrypted PDF rejected")

        for page in reader.pages:

            text += (page.extract_text() or "") + "\n"

            if len(text) > MAX_EXTRACTED_CHARS:
                raise ValueError("Text extraction limit exceeded")

    elif extension == ".docx":

        document = Document(path)

        for paragraph in document.paragraphs:

            text += paragraph.text + "\n"

            if len(text) > MAX_EXTRACTED_CHARS:
                raise ValueError("Text extraction limit exceeded")

        for table in document.tables:

            for row in table.rows:

                text += " | ".join(
                    cell.text for cell in row.cells
                ) + "\n"

                if len(text) > MAX_EXTRACTED_CHARS:
                    raise ValueError("Text extraction limit exceeded")

    elif extension == ".pptx":

        presentation = Presentation(path)

        for slide in presentation.slides:

            for shape in slide.shapes:

                if hasattr(shape, "text"):
                    text += shape.text + "\n"

                if len(text) > MAX_EXTRACTED_CHARS:
                    raise ValueError("Text extraction limit exceeded")

    elif extension == ".txt":

        with open(
            path,
            "r",
            encoding="utf-8"
        ) as file:

            text = file.read(MAX_EXTRACTED_CHARS + 1)

        if len(text) > MAX_EXTRACTED_CHARS:
            raise ValueError("Text extraction limit exceeded")

    else:
        raise ValueError("OCR not implemented for image files")

    return text


# ==========================================
# 7. PROMPT INJECTION DETECTION
# ==========================================

def detect_prompt_injection(extracted_text):

    findings = []

    for pattern in PROMPT_INJECTION_PATTERNS:

        if re.search(
            pattern,
            extracted_text,
            re.IGNORECASE
        ):
            findings.append(pattern)

    if findings:

        return {
            "status": "QUARANTINED",
            "reason": "Potential prompt injection detected",
            "findings": findings
        }

    return {
        "status": "SAFE",
        "reason": "No known injection patterns detected"
    }


# ==========================================
# 8. MAIN SECURITY SCANNER
# ==========================================

def scan_document(path, filename):

    extension = Path(filename).suffix.lower()

    checks = {}

    if extension not in ALLOWED_EXTENSIONS:

        return {
            "status": "REJECTED",
            "reason": "Unsupported file extension"
        }

    # Magic bytes

    magic_ok = validate_magic_bytes(
        path,
        extension
    )

    checks["magic_bytes"] = magic_ok

    if not magic_ok:

        return {
            "status": "REJECTED",
            "reason": "File signature mismatch",
            "checks": checks
        }

    # MIME

    mime_ok, detected_mime = validate_mime(
        path,
        extension
    )

    checks["mime_validation"] = {
        "passed": mime_ok,
        "detected": detected_mime
    }

    if not mime_ok:

        return {
            "status": "REJECTED",
            "reason": "MIME type mismatch",
            "checks": checks
        }

    # Archive

    archive_ok, archive_message = inspect_archive(
        path,
        extension
    )

    checks["archive_inspection"] = {
        "passed": archive_ok,
        "message": archive_message
    }

    if not archive_ok:

        return {
            "status": "REJECTED",
            "reason": archive_message,
            "checks": checks
        }

    # PDF

    pdf_ok, pdf_message = inspect_pdf(
        path,
        extension
    )

    checks["pdf_inspection"] = {
        "passed": pdf_ok,
        "message": pdf_message
    }

    if not pdf_ok:

        return {
            "status": "QUARANTINED",
            "reason": pdf_message,
            "checks": checks
        }

    # Text extraction and prompt injection (skip for image files where OCR runs later)

    if extension in {".png", ".jpg", ".jpeg"}:
        checks["prompt_injection"] = {
            "status": "SAFE",
            "reason": "Text extraction skipped for image file",
        }
    else:
        try:

            extracted_text = extract_document_text(
                path,
                extension
            )

            injection_result = detect_prompt_injection(
                extracted_text
            )

            checks["prompt_injection"] = injection_result

            if injection_result["status"] != "SAFE":

                return {
                    "status": "QUARANTINED",
                    "reason": injection_result["reason"],
                    "checks": checks
                }

        except Exception:

            return {
                "status": "QUARANTINED",
                "reason": "Document extraction or validation failed",
                "checks": checks
            }

    return {
        "status": "SAFE",
        "reason": "All implemented security checks passed",
        "sha256": calculate_hash(path),
        "checks": checks
    }


# ==========================================
# 9. FASTAPI UPLOAD ENDPOINT
# ==========================================

@app.post("/scan-document")

async def upload_document(file: UploadFile = File(...)):

    if not file.filename:
        raise HTTPException(
            status_code=400,
            detail="Missing filename"
        )

    # Ignore the client-supplied path.
    filename = Path(file.filename).name
    extension = Path(filename).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:

        raise HTTPException(
            status_code=400,
            detail="Unsupported file type"
        )

    temp_path = None

    try:

        with tempfile.NamedTemporaryFile(
            suffix=extension,
            delete=False
        ) as temp:

            temp_path = temp.name
            total_size = 0

            while True:

                chunk = await file.read(1024 * 1024)

                if not chunk:
                    break

                total_size += len(chunk)

                if total_size > MAX_FILE_SIZE:

                    raise HTTPException(
                        status_code=413,
                        detail="File exceeds 15 MB limit"
                    )

                temp.write(chunk)

        if total_size == 0:

            raise HTTPException(
                status_code=400,
                detail="Empty file"
            )

        result = scan_document(
            temp_path,
            filename
        )

        result["filename"] = filename
        result["file_size"] = total_size
        result["scan_id"] = str(uuid.uuid4())

        return JSONResponse(
            status_code=200,
            content=result
        )

    finally:

        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)

        await file.close()


# ==========================================
# 10. HEALTH CHECK
# ==========================================

@app.get("/health")

def health():

    return {
        "service": "LumiLearn Security Scanner",
        "status": "running",
        "antivirus": "Not configured"
    }


# ==========================================
# START SERVER
# ==========================================

if __name__ == "__main__":

    import uvicorn

    uvicorn.run(
        app,
        host="127.0.0.1",
        port=8000
    )
