"""Knowledge Network routes: connected topic graph, dependencies, and next-step recommendations."""

from collections import defaultdict
import re
from typing import Any, Dict, List, Optional, Set
from uuid import UUID

from fastapi import APIRouter, Header, Query

from app.core.auth import resolve_user_id
from app.core.supabase_client import get_supabase_client

router = APIRouter(tags=["Knowledge Network"])

_STOPWORDS: Set[str] = {
    "the", "and", "for", "with", "into", "from", "that", "this", "what", "how",
    "introduction", "overview", "basics", "fundamentals", "advanced", "part",
    "unit", "chapter", "module", "topic", "lesson", "study", "notes", "of", "in",
    "to", "on", "at", "by", "an", "as", "is", "are", "or",
}


def _extract_keywords(text: str) -> Set[str]:
    words = re.findall(r"[a-zA-Z0-9]{3,}", (text or "").lower())
    return {w for w in words if w not in _STOPWORDS}


@router.get("/api/knowledge-network")
def get_knowledge_network(
    user_id: Optional[UUID] = Query(default=None),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """Build a connected knowledge network across all of the user's study materials."""
    uid = resolve_user_id(authorization, str(user_id) if user_id else None)
    sb = get_supabase_client()

    subjects = (
        sb.table("subjects")
        .select("*")
        .eq("user_id", uid)
        .order("sort_order")
        .execute()
        .data
        or []
    )
    if not subjects:
        return {
            "nodes": [],
            "edges": [],
            "recommendations": [],
            "subjects": [],
            "stats": {
                "total_topics": 0,
                "total_connections": 0,
                "mastered_count": 0,
                "documents_connected": 0,
            },
        }

    subject_map = {s["id"]: s for s in subjects}
    subject_ids = list(subject_map.keys())

    modules = (
        sb.table("modules")
        .select("*")
        .eq("user_id", uid)
        .in_("subject_id", subject_ids)
        .order("sort_order")
        .execute()
        .data
        or []
    )
    module_map = {m["id"]: m for m in modules}

    topics = (
        sb.table("topics")
        .select("*")
        .eq("user_id", uid)
        .in_("subject_id", subject_ids)
        .order("sort_order")
        .execute()
        .data
        or []
    )
    if not topics:
        return {
            "nodes": [],
            "edges": [],
            "recommendations": [],
            "subjects": [{"id": s["id"], "title": s.get("title") or s.get("name") or "Subject"} for s in subjects],
            "stats": {
                "total_topics": 0,
                "total_connections": 0,
                "mastered_count": 0,
                "documents_connected": 0,
            },
        }

    topic_ids = [t["id"] for t in topics]

    # Fetch mastery/progress per topic from topic_mastery
    progress_rows: List[Dict[str, Any]] = []
    try:
        progress_rows = (
            sb.table("topic_mastery")
            .select("topic_id, mastery_score, status")
            .eq("user_id", uid)
            .in_("topic_id", topic_ids)
            .execute()
            .data
            or []
        )
    except Exception:
        progress_rows = []
    progress_map = {p["topic_id"]: p for p in progress_rows}

    # Fetch source documents & page/slide citations linked to topics
    topic_sources: List[Dict[str, Any]] = []
    try:
        topic_sources = (
            sb.table("topic_sources")
            .select("*")
            .in_("topic_id", topic_ids)
            .execute()
            .data
            or []
        )
    except Exception:
        topic_sources = []

    doc_ids = list({ts["document_id"] for ts in topic_sources if ts.get("document_id")})
    doc_names: Dict[str, str] = {}
    if doc_ids:
        try:
            docs = (
                sb.table("documents")
                .select("id, file_name, title")
                .in_("id", doc_ids)
                .execute()
                .data
                or []
            )
            doc_names = {
                d["id"]: d.get("title") or d.get("file_name") or d["id"]
                for d in docs
            }
        except Exception:
            doc_names = {}

    topic_docs: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    topic_doc_ids: Dict[str, Set[str]] = defaultdict(set)
    for ts in topic_sources:
        tid = ts.get("topic_id")
        did = ts.get("document_id")
        if tid and did:
            page_num = ts.get("source_page") or ts.get("page_number")
            slide_num = ts.get("source_slide") or ts.get("slide_number")
            if did not in topic_doc_ids[tid]:
                topic_doc_ids[tid].add(did)
                topic_docs[tid].append({
                    "id": did,
                    "name": doc_names.get(did, did),
                    "page": page_num,
                    "slide": slide_num,
                })

    # Build nodes
    nodes: List[Dict[str, Any]] = []
    node_map: Dict[str, Dict[str, Any]] = {}
    keywords_by_topic: Dict[str, Set[str]] = {}

    for t in topics:
        tid = t["id"]
        prog = progress_map.get(tid, {})
        mastery = float(prog.get("mastery_score") or 0)
        prog_status = str(prog.get("status") or "").lower()
        if mastery >= 70 or prog_status in ("mastered", "completed") or bool(prog.get("is_completed")):
            node_status = "mastered"
        elif 0 < mastery < 50 or prog_status in ("weak", "needs_review"):
            node_status = "weak"
        elif mastery >= 50 or prog_status == "in_progress":
            node_status = "learning"
        else:
            node_status = "available"

        subj = subject_map.get(t.get("subject_id"), {})
        mod = module_map.get(t.get("module_id"), {})
        node = {
            "id": tid,
            "title": t.get("title") or "Untitled Topic",
            "description": t.get("description") or "",
            "subject_id": t.get("subject_id"),
            "subject_title": subj.get("title") or subj.get("name") or "General",
            "module_id": t.get("module_id"),
            "module_title": mod.get("title") or "Module",
            "difficulty": t.get("difficulty") or "intermediate",
            "sort_order": t.get("sort_order") or 0,
            "mastery_score": round(mastery, 1),
            "status": node_status,
            "source_documents": topic_docs.get(tid, []),
        }
        nodes.append(node)
        node_map[tid] = node
        keywords_by_topic[tid] = _extract_keywords(f"{node['title']} {node['description']}")

    edges: List[Dict[str, Any]] = []
    seen_edges: Set[tuple[str, str, str]] = set()
    prereqs_of: Dict[str, List[str]] = defaultdict(list)
    unlocks_of: Dict[str, List[str]] = defaultdict(list)

    def _add_edge(source: str, target: str, edge_type: str, reason: str) -> None:
        if source == target:
            return
        key = (source, target, edge_type)
        if key in seen_edges:
            return
        seen_edges.add(key)
        edges.append({
            "id": f"{source}->{target}:{edge_type}",
            "source": source,
            "target": target,
            "type": edge_type,
            "reason": reason,
        })
        if edge_type == "prerequisite":
            prereqs_of[target].append(source)
            unlocks_of[source].append(target)

    # 1. Prerequisite edges within each module (ordered by sort_order)
    topics_by_module: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for node in nodes:
        if node["module_id"]:
            topics_by_module[node["module_id"]].append(node)

    for mod_id, mod_topics in topics_by_module.items():
        ordered = sorted(mod_topics, key=lambda x: x["sort_order"])
        for i in range(len(ordered) - 1):
            _add_edge(
                ordered[i]["id"],
                ordered[i + 1]["id"],
                "prerequisite",
                f"Builds on {ordered[i]['title']} in {ordered[i]['module_title']}",
            )

    # 2. Module-to-module progression within each subject
    modules_by_subject: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for m in modules:
        modules_by_subject[m["subject_id"]].append(m)

    for subj_id, subj_mods in modules_by_subject.items():
        ordered_mods = sorted(subj_mods, key=lambda x: x.get("sort_order") or 0)
        for i in range(len(ordered_mods) - 1):
            prev_topics = sorted(
                topics_by_module.get(ordered_mods[i]["id"], []),
                key=lambda x: x["sort_order"],
            )
            next_topics = sorted(
                topics_by_module.get(ordered_mods[i + 1]["id"], []),
                key=lambda x: x["sort_order"],
            )
            if prev_topics and next_topics:
                _add_edge(
                    prev_topics[-1]["id"],
                    next_topics[0]["id"],
                    "prerequisite",
                    f"Continues from {ordered_mods[i]['title']} to {ordered_mods[i + 1]['title']}",
                )

    # 3. Cross-topic / cross-material relation edges (shared source documents or shared keywords)
    for i in range(len(nodes)):
        for j in range(i + 1, len(nodes)):
            a, b = nodes[i], nodes[j]
            shared_docs = topic_doc_ids[a["id"]] & topic_doc_ids[b["id"]]
            if shared_docs:
                doc_label = doc_names.get(next(iter(shared_docs)), "shared study material")
                _add_edge(
                    a["id"],
                    b["id"],
                    "related",
                    f"Connected via {doc_label}",
                )
                continue

            # Cross-subject or cross-module keyword overlap
            if a["subject_id"] != b["subject_id"] or a["module_id"] != b["module_id"]:
                overlap = keywords_by_topic[a["id"]] & keywords_by_topic[b["id"]]
                if len(overlap) >= 2:
                    sample = ", ".join(sorted(overlap)[:3])
                    _add_edge(
                        a["id"],
                        b["id"],
                        "related",
                        f"Shared concepts: {sample}",
                    )

    # 4. Mark locked topics, detect knowledge gaps, and compute explainable recommendations
    recommendations: List[Dict[str, Any]] = []
    knowledge_gaps: List[Dict[str, Any]] = []

    for node in nodes:
        prereqs = prereqs_of.get(node["id"], [])
        unmet = [
            node_map[pid]["title"]
            for pid in prereqs
            if pid in node_map and node_map[pid]["status"] != "mastered"
        ]
        if node["status"] == "available" and unmet:
            node["status"] = "locked"

        if node["status"] == "weak":
            knowledge_gaps.append({
                "topic_id": node["id"],
                "title": node["title"],
                "subject_title": node["subject_title"],
                "gap_type": "weak_concept",
                "mastery_score": node["mastery_score"],
                "message": f"Low mastery ({node['mastery_score']}%) — revise before advancing.",
            })
        elif unmet and node["status"] in ("learning", "locked"):
            knowledge_gaps.append({
                "topic_id": node["id"],
                "title": node["title"],
                "subject_title": node["subject_title"],
                "gap_type": "missing_prerequisite",
                "mastery_score": node["mastery_score"],
                "message": f"Missing prerequisite: {', '.join(unmet[:2])}",
            })

        if node["status"] == "mastered":
            continue

        ready = len(unmet) == 0
        downstream_count = len(unlocks_of.get(node["id"], []))
        score = (
            (100 if ready else 20)
            + downstream_count * 15
            + (35 if node["status"] == "weak" else 25 if node["status"] == "learning" else 0)
        )

        if node["status"] == "weak":
            why = f"Your mastery is {node['mastery_score']}% — strengthening this weak area prevents gaps later."
        elif ready and prereqs:
            why = "All prerequisites are mastered — you are ready for this next step."
        elif ready:
            why = "Foundational topic with no unmet prerequisites — ideal starting point."
        else:
            why = f"Unlocks {downstream_count} downstream topic(s) after completing {', '.join(unmet[:2])}."

        mastered_prereqs = [
            node_map[pid]["title"]
            for pid in prereqs
            if pid in node_map and node_map[pid]["status"] == "mastered"
        ]
        if mastered_prereqs:
            how_it_connects = f"Builds directly on mastered concept(s): {', '.join(mastered_prereqs[:2])}."
        elif node["source_documents"]:
            how_it_connects = f"Grounded in {node['source_documents'][0]['name']}."
        else:
            how_it_connects = f"Part of {node['subject_title']} ({node['module_title']})."

        recommendations.append({
            "topic_id": node["id"],
            "title": node["title"],
            "subject_title": node["subject_title"],
            "module_title": node["module_title"],
            "difficulty": node["difficulty"],
            "mastery_score": node["mastery_score"],
            "ready": ready,
            "unlocks_count": downstream_count,
            "reason": why,
            "why": why,
            "how_it_connects": how_it_connects,
            "_score": score,
        })

    recommendations.sort(key=lambda r: (-r["_score"], r["title"]))
    for r in recommendations:
        r.pop("_score", None)

    mastered_count = sum(1 for n in nodes if n["status"] == "mastered")

    return {
        "nodes": nodes,
        "edges": edges,
        "recommendations": recommendations[:6],
        "knowledge_gaps": knowledge_gaps[:8],
        "subjects": [{"id": s["id"], "title": s.get("title") or s.get("name") or "Subject"} for s in subjects],
        "stats": {
            "total_topics": len(nodes),
            "total_connections": len(edges),
            "mastered_count": mastered_count,
            "documents_connected": len(doc_ids),
            "gaps_count": len(knowledge_gaps),
        },
    }
