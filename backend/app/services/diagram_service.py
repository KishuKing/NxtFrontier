"""AI Diagram Practice & Evaluation service: Wikimedia/Wikipedia fetching, Pillow + Gemini Vision verification, caching, and rubric grading."""

from concurrent.futures import ThreadPoolExecutor, as_completed
import io
import json
import logging
from pathlib import Path
import re
from typing import Any, Dict, List, Optional
from uuid import uuid4

import httpx
from PIL import Image
from pydantic import BaseModel, Field

from app.core.gemini_client import generate_structured_json, generate_structured_json_with_images

logger = logging.getLogger(__name__)


class DiagramSearchQueriesSchema(BaseModel):
    queries: List[str] = Field(default_factory=list)


class DiagramVerificationSchema(BaseModel):
    is_technical_diagram: bool
    represents_requested_topic: bool
    diagram_type: str = "diagram"
    title: str = ""
    detected_components: List[str] = Field(default_factory=list)
    detected_labels: List[str] = Field(default_factory=list)
    description: str = ""
    confidence: float = 0.0
    rejection_reason: Optional[str] = None


class DiagramEvaluationSchema(BaseModel):
    components: float = 0.0
    connections: float = 0.0
    labels: float = 0.0
    arrow_directions: float = 0.0
    structure: float = 0.0
    summary: str = ""
    correct_components: List[str] = Field(default_factory=list)
    missing_components: List[str] = Field(default_factory=list)
    structural_issues: List[str] = Field(default_factory=list)
    suggestions: List[str] = Field(default_factory=list)

_USER_AGENT = "LearnSphereAI/1.0 (https://learnsphere.local; mailto:support@learnsphere.local) httpx/0.28"
_CACHE_DIR = Path(__file__).resolve().parents[2] / ".diagram_cache"
_CACHE_DIR.mkdir(parents=True, exist_ok=True)
_MEMORY_CACHE: Dict[str, Dict[str, Any]] = {}


def _strip_html(raw: str) -> str:
    return re.sub(r"<[^>]+>", "", raw or "").strip()


def _download_and_validate_image(url: str) -> Optional[tuple[bytes, str]]:
    """Download image bytes with compliant User-Agent and validate with Pillow."""
    try:
        with httpx.Client(timeout=15.0, follow_redirects=True, verify=False, headers={"User-Agent": _USER_AGENT}) as client:
            resp = client.get(url)
            if resp.status_code != 200 or not resp.content:
                return None
            content_type = (resp.headers.get("content-type") or "image/png").split(";")[0].strip().lower()
            if not content_type.startswith("image/"):
                return None
            img = Image.open(io.BytesIO(resp.content))
            img.verify()
            return resp.content, content_type
    except Exception as exc:
        logger.debug("Image download/validation failed for %s: %s", url, exc)
        return None


def _search_geeksforgeeks_diagrams(query: str) -> List[Dict[str, Any]]:
    """Search GeeksforGeeks articles (direct slug + search) and extract diagram image URLs."""
    results: List[Dict[str, Any]] = []
    seen_urls: set[str] = set()
    browser_ua = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
    slug = re.sub(r"[^a-z0-9]+", "-", query.lower()).strip("-")
    candidate_articles: List[str] = []
    if slug:
        candidate_articles.append(f"https://www.geeksforgeeks.org/{slug}/")

    try:
        with httpx.Client(
            timeout=12.0,
            follow_redirects=True,
            verify=False,
            headers={"User-Agent": browser_ua},
        ) as client:
            search_resp = client.get("https://www.geeksforgeeks.org/", params={"s": query})
            if search_resp.status_code == 200:
                found_urls = re.findall(
                    r'https://www\.geeksforgeeks\.org/[a-z0-9-]+/?',
                    search_resp.text,
                )
                for u in found_urls:
                    if any(skip in u for skip in ("/tag/", "/category/", "/wp-", "/author/", "/page/")):
                        continue
                    if u not in candidate_articles:
                        candidate_articles.append(u)
                    if len(candidate_articles) >= 4:
                        break

            for art_url in candidate_articles[:4]:
                art_resp = client.get(art_url)
                if art_resp.status_code != 200:
                    continue
                img_urls = re.findall(
                    r'https://media\.geeksforgeeks\.org/wp-content/uploads/[^\s"\'<>]+\.(?:png|jpg|jpeg|webp)',
                    art_resp.text,
                    flags=re.IGNORECASE,
                )
                for img_url in img_urls:
                    if img_url in seen_urls or any(
                        skip in img_url.lower() for skip in ("logo", "icon", "avatar", "banner", "thumb")
                    ):
                        continue
                    seen_urls.add(img_url)
                    results.append({
                        "image_url": img_url,
                        "external_source_url": art_url,
                        "source_title": f"GeeksforGeeks — {query}",
                        "author": "GeeksforGeeks",
                        "license": "GeeksforGeeks Educational Reference",
                        "license_url": art_url,
                        "license_unclear": True,
                    })
                    if len(results) >= 6:
                        return results
    except Exception as exc:
        logger.warning("GeeksforGeeks diagram search failed for '%s': %s", query, exc)
    return results


def _search_wikimedia_commons(query: str) -> List[Dict[str, Any]]:
    """Query Wikimedia Commons API (gsrnamespace=6, prop=imageinfo) without HTML scraping."""
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrsearch": query,
        "gsrnamespace": 6,
        "gsrlimit": 5,
        "prop": "imageinfo",
        "iiprop": "url|extmetadata|mime",
        "iiurlwidth": 1200,
    }
    try:
        with httpx.Client(timeout=12.0, verify=False, headers={"User-Agent": _USER_AGENT}) as client:
            resp = client.get("https://commons.wikimedia.org/w/api.php", params=params)
            if resp.status_code != 200:
                return []
            pages = resp.json().get("query", {}).get("pages", {})
            results: List[Dict[str, Any]] = []
            for page in pages.values():
                info_list = page.get("imageinfo") or []
                if not info_list:
                    continue
                info = info_list[0]
                mime = (info.get("mime") or "").lower()
                title_lower = (page.get("title") or "").lower()
                if mime in ("application/pdf", "image/vnd.djvu") or title_lower.endswith((".pdf", ".djvu")):
                    continue
                img_url = info.get("thumburl") or info.get("url")
                if not img_url:
                    continue
                meta = info.get("extmetadata") or {}
                author = _strip_html((meta.get("Artist") or {}).get("value", ""))
                license_name = _strip_html((meta.get("LicenseShortName") or {}).get("value", ""))
                license_url = (meta.get("LicenseUrl") or {}).get("value", "")
                results.append({
                    "image_url": img_url,
                    "external_source_url": info.get("descriptionurl") or f"https://commons.wikimedia.org/wiki/{page.get('title', '').replace(' ', '_')}",
                    "source_title": _strip_html(page.get("title", "")).replace("File:", ""),
                    "author": author or "Wikimedia Commons Contributor",
                    "license": license_name or "Unknown",
                    "license_url": license_url or "",
                    "license_unclear": not bool(license_name),
                })
            return results
    except Exception as exc:
        logger.warning("Wikimedia Commons search failed for '%s': %s", query, exc)
        return []


def _search_wikipedia_images(query: str) -> List[Dict[str, Any]]:
    """Fallback to Wikipedia MediaWiki API (prop=pageimages|info)."""
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrsearch": query,
        "gsrlimit": 4,
        "prop": "pageimages|info",
        "piprop": "original|thumbnail",
        "pithumbsize": 1200,
        "inprop": "url",
    }
    try:
        with httpx.Client(timeout=12.0, verify=False, headers={"User-Agent": _USER_AGENT}) as client:
            resp = client.get("https://en.wikipedia.org/w/api.php", params=params)
            if resp.status_code != 200:
                return []
            pages = resp.json().get("query", {}).get("pages", {})
            results: List[Dict[str, Any]] = []
            for page in pages.values():
                img_url = (page.get("original") or {}).get("source") or (page.get("thumbnail") or {}).get("source")
                if not img_url:
                    continue
                results.append({
                    "image_url": img_url,
                    "external_source_url": page.get("fullurl") or "https://en.wikipedia.org",
                    "source_title": page.get("title") or query,
                    "author": "Wikipedia / Wikimedia Contributors",
                    "license": "CC BY-SA (check source)",
                    "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
                    "license_unclear": True,
                })
            return results
    except Exception as exc:
        logger.warning("Wikipedia image search failed for '%s': %s", query, exc)
        return []


def _generate_search_queries(topic_title: str, subject_title: str = "") -> List[str]:
    """Ask Gemini for 3 concrete, visual educational diagram search queries."""
    try:
        res, _model_used = generate_structured_json(
            prompt=(
                f"Generate 3 concrete, visual educational diagram search queries for Wikimedia Commons "
                f"for the topic '{topic_title}' (subject: '{subject_title or 'General'}').\n"
                "Use specific physical/technical diagram terms (e.g., for 'Guided (Wired) Transmission Media' "
                "use 'coaxial cable diagram', 'twisted pair cable', 'optical fiber structure'). "
                "Avoid generic words like 'introduction', 'overview', 'horizon', or 'media' alone."
            ),
            response_schema=DiagramSearchQueriesSchema,
        )
        queries = [str(q).strip() for q in res.queries if str(q).strip()]
        if queries:
            return queries[:3]
    except Exception as exc:
        logger.warning("Gemini query generation failed for '%s': %s", topic_title, exc)
    return [f"{topic_title} diagram", f"{topic_title} schematic", topic_title]


def _verify_and_extract_diagram(
    topic_title: str,
    img_bytes: bytes,
    mime_type: str,
    source_url: str = "",
) -> Optional[Dict[str, Any]]:
    """Use Gemini Vision to verify the image is a real, topic-relevant educational diagram."""
    try:
        res, model_used = generate_structured_json_with_images(
            prompt=(
                f"You are a strict educational diagram verifier. Inspect this image for the topic '{topic_title}'.\n"
                "1. is_technical_diagram MUST be true ONLY for clear labeled diagrams, schematics, block diagrams, "
                "flowcharts, or technical illustrations.\n"
                "2. represents_requested_topic MUST be true ONLY if it directly depicts '{topic_title}'.\n"
                "3. Reject ordinary photographs, book covers, scanned pages, logos, portraits, or unrelated diagrams."
            ),
            images=[(img_bytes, mime_type)],
            response_schema=DiagramVerificationSchema,
        )
        logger.info(
            "Diagram verification: source=%s mime=%s model=%s tech=%s topic_match=%s reason=%s",
            source_url,
            mime_type,
            model_used,
            res.is_technical_diagram,
            res.represents_requested_topic,
            res.rejection_reason,
        )
        if not res.is_technical_diagram or not res.represents_requested_topic:
            return None
        return {
            "title": res.title,
            "category": res.diagram_type,
            "components": res.detected_components,
            "labels": res.detected_labels,
            "description": res.description,
        }
    except Exception as exc:
        logger.warning("Gemini Vision diagram verification failed: %s", exc)
        return None


def fetch_diagram_for_topic(topic: Dict[str, Any], subject_title: str = "") -> Dict[str, Any]:
    """Fetch, validate, and cache 1 verified educational diagram for a topic."""
    topic_id = str(topic["id"])
    topic_title = topic.get("title") or "Topic"

    if topic_id in _MEMORY_CACHE:
        return _MEMORY_CACHE[topic_id]

    cache_file = _CACHE_DIR / f"{topic_id}.json"
    if cache_file.exists():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            _MEMORY_CACHE[topic_id] = cached
            return cached
        except Exception:
            pass

    queries = _generate_search_queries(topic_title, subject_title)
    candidates: List[Dict[str, Any]] = []
    # 1. Prioritize standardized GeeksforGeeks diagrams
    for q in queries[:2]:
        candidates.extend(_search_geeksforgeeks_diagrams(q))
        if len(candidates) >= 4:
            break
    # 2. Fallback to Wikimedia Commons & Wikipedia
    if len(candidates) < 4:
        for q in queries:
            candidates.extend(_search_wikimedia_commons(q))
            if len(candidates) >= 6:
                break
    if not candidates:
        for q in queries[:2]:
            candidates.extend(_search_wikipedia_images(q))
            if candidates:
                break

    for cand in candidates[:6]:
        downloaded = _download_and_validate_image(cand["image_url"])
        if not downloaded:
            continue
        img_bytes, mime_type = downloaded
        verified = _verify_and_extract_diagram(topic_title, img_bytes, mime_type, cand["image_url"])
        if not verified:
            continue

        result = {
            "id": str(uuid4()),
            "topic_id": topic_id,
            "topic_title": topic_title,
            "title": verified.get("title") or cand["source_title"] or topic_title,
            "category": verified.get("category") or "diagram",
            "components": verified.get("components") or [],
            "labels": verified.get("labels") or [],
            "description": verified.get("description") or "",
            "image_url": cand["image_url"],
            "external_source_url": cand["external_source_url"],
            "source_title": cand["source_title"],
            "author": cand["author"],
            "license": cand["license"],
            "license_url": cand["license_url"],
            "license_unclear": bool(cand["license_unclear"]),
            "verified": True,
        }
        _MEMORY_CACHE[topic_id] = result
        try:
            cache_file.write_text(json.dumps(result, indent=2), encoding="utf-8")
        except Exception:
            pass
        return result

    fallback = {
        "id": str(uuid4()),
        "topic_id": topic_id,
        "topic_title": topic_title,
        "title": topic_title,
        "category": "diagram",
        "components": [],
        "labels": [],
        "description": f"Practice drawing the key concepts and relationships for {topic_title}.",
        "image_url": "",
        "external_source_url": "",
        "source_title": "",
        "author": "",
        "license": "",
        "license_url": "",
        "license_unclear": True,
        "verified": False,
    }
    return fallback


def fetch_diagrams_for_module(topics: List[Dict[str, Any]], subject_title: str = "") -> List[Dict[str, Any]]:
    """Fetch 1 verified educational diagram per topic in parallel using ThreadPoolExecutor."""
    if not topics:
        return []
    results_by_id: Dict[str, Dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=min(6, len(topics))) as pool:
        futures = {pool.submit(fetch_diagram_for_topic, t, subject_title): str(t["id"]) for t in topics}
        for fut in as_completed(futures):
            tid = futures[fut]
            try:
                results_by_id[tid] = fut.result()
            except Exception as exc:
                logger.warning("Parallel diagram fetch failed for topic %s: %s", tid, exc)
    return [results_by_id[str(t["id"])] for t in topics if str(t["id"]) in results_by_id]


def evaluate_student_diagram(
    topic_title: str,
    reference_diagram: Dict[str, Any],
    student_png_bytes: bytes,
    strokes: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Grade student drawing against reference diagram on 5 weighted criteria."""
    non_eraser_strokes = [s for s in strokes if s.get("tool") != "eraser"]
    if not non_eraser_strokes or len(student_png_bytes) < 500:
        return {
            "score": 0,
            "xp_earned": 0,
            "criteria": {
                "components": 0,
                "connections": 0,
                "labels": 0,
                "arrow_directions": 0,
                "structure": 0,
            },
            "summary": "The canvas is blank or contains no drawn diagram strokes.",
            "correct_components": [],
            "missing_components": reference_diagram.get("components") or [],
            "structural_issues": ["No diagram elements were drawn."],
            "suggestions": ["Draw the main components and connect them with labeled arrows."],
        }

    images: List[tuple[bytes, str]] = []
    ref_url = reference_diagram.get("image_url") or ""
    if ref_url:
        ref_dl = _download_and_validate_image(ref_url)
        if ref_dl:
            images.append(ref_dl)
    images.append((student_png_bytes, "image/png"))

    stroke_summary = {
        "total_strokes": len(non_eraser_strokes),
        "tools_used": list({s.get("tool", "pen") for s in non_eraser_strokes}),
        "shapes": [s.get("shape_type", "freehand") for s in non_eraser_strokes[:40]],
    }

    prompt = (
        f"You are an expert STEM diagram evaluator grading a student's hand-drawn diagram for '{topic_title}'.\n"
        f"Reference components: {reference_diagram.get('components', [])}\n"
        f"Reference description: {reference_diagram.get('description', '')}\n"
        f"Student stroke geometry summary: {json.dumps(stroke_summary)}\n\n"
        "Grade STRICTLY on these 5 weighted criteria (each 0-100), NOT on pixel or color similarity:\n"
        "- components (30%): Are the key components present?\n"
        "- connections (25%): Are components connected accurately?\n"
        "- labels (20%): Are components/connections clearly labeled?\n"
        "- arrow_directions (15%): Do arrows/flow directions match the concept?\n"
        "- structure (10%): Is the overall spatial layout logical?\n\n"
        "Return strict JSON:\n"
        "{\n"
        '  "components": 0-100,\n'
        '  "connections": 0-100,\n'
        '  "labels": 0-100,\n'
        '  "arrow_directions": 0-100,\n'
        '  "structure": 0-100,\n'
        '  "summary": "concise evaluation summary",\n'
        '  "correct_components": ["..."],\n'
        '  "missing_components": ["..."],\n'
        '  "structural_issues": ["..."],\n'
        '  "suggestions": ["..."]\n'
        "}"
    )

    res, _model_used = generate_structured_json_with_images(
        prompt=prompt,
        images=images,
        response_schema=DiagramEvaluationSchema,
    )
    c_comp = float(res.components)
    c_conn = float(res.connections)
    c_lbl = float(res.labels)
    c_arr = float(res.arrow_directions)
    c_str = float(res.structure)

    weighted = round(c_comp * 0.30 + c_conn * 0.25 + c_lbl * 0.20 + c_arr * 0.15 + c_str * 0.10)
    xp = max(10, round(weighted * 0.5)) if weighted > 0 else 0

    return {
        "score": weighted,
        "xp_earned": xp,
        "criteria": {
            "components": round(c_comp),
            "connections": round(c_conn),
            "labels": round(c_lbl),
            "arrow_directions": round(c_arr),
            "structure": round(c_str),
        },
        "summary": res.summary or "Evaluation complete.",
        "correct_components": res.correct_components,
        "missing_components": res.missing_components,
        "structural_issues": res.structural_issues,
        "suggestions": res.suggestions,
    }
