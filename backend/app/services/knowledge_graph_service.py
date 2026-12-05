"""Connected Knowledge Network: topic dependency graph, next-step engine, and caching."""

import hashlib
import json
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.gemini_client import generate_structured_json
from app.core.supabase_client import get_supabase_client
from app.models.schemas import KnowledgeGraphAI

_GRAPH_CACHE_PATH = Path(tempfile.gettempdir()) / "learnsphere_knowledge_graph.json"
_graph_cache: Dict[str, Dict[str, Any]] = {}

VALID_RELATIONS = {"prerequisite_of", "relates_to", "applied_in"}


def _load_graph_cache() -> None:
    if not _GRAPH_CACHE_PATH.exists():
        return
    try:
        raw = json.loads(_GRAPH_CACHE_PATH.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            _graph_cache.update(raw)
    except Exception:
        pass


def _persist_graph_cache() -> None:
    try:
        _GRAPH_CACHE_PATH.write_text(json.dumps(_graph_cache, default=str), encoding="utf-8")
    except Exception:
        pass


_load_graph_cache()


def clear_graph_cache() -> None:
    """Clear in-memory graph cache (for tests)."""
    _graph_cache.clear()


def _topics_fingerprint(topics: List[Dict[str, Any]]) -> str:
    ids = sorted(f"{t['id']}:{t.get('title', '')}" for t in topics)
    return hashlib.sha256("|".join(ids).encode("utf-8")).hexdigest()[:16]


def _build_fallback_edges(
    topics: List[Dict[str, Any]],
    sources_by_topic: Dict[str, List[Dict[str, Any]]],
) -> List[Dict[str, Any]]:
    """Build deterministic prerequisite & relation edges from sort_order, shared docs, and concepts."""
    edges: List[Dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()

    # 1. Sequential module progression: topic i -> topic i+1 within the same module
    by_module: Dict[str, List[Dict[str, Any]]] = {}
    for t in topics:
        mid = t.get("module_id") or t.get("subject_id") or "default"
        by_module.setdefault(mid, []).append(t)

    for mod_topics in by_module.values():
        ordered = sorted(mod_topics, key=lambda x: (x.get("sort_order") or 0, x.get("title") or ""))
        for i in range(len(ordered) - 1):
            src, tgt = ordered[i], ordered[i + 1]
            key = (src["id"], tgt["id"], "prerequisite_of")
            if key not in seen:
                seen.add(key)
                edges.append(
                    {
                        "source_topic_id": src["id"],
                        "target_topic_id": tgt["id"],
                        "relation_type": "prerequisite_of",
                        "reason": f"'{src['title']}' introduces foundational concepts for '{tgt['title']}'.",
                    }
                )

    # 2. Cross-topic relation edges when two topics share source documents or overlapping concepts
    for i in range(len(topics)):
        for j in range(i + 1, len(topics)):
            t1, t2 = topics[i], topics[j]
            docs1 = {s.get("document_id") for s in sources_by_topic.get(t1["id"], []) if s.get("document_id")}
            docs2 = {s.get("document_id") for s in sources_by_topic.get(t2["id"], []) if s.get("document_id")}
            shared_docs = docs1 & docs2

            c1 = {str(c).lower() for c in (t1.get("key_concepts") or [])}
            c2 = {str(c).lower() for c in (t2.get("key_concepts") or [])}
            shared_concepts = c1 & c2

            if shared_concepts or (shared_docs and t1.get("module_id") != t2.get("module_id")):
                key = (t1["id"], t2["id"], "relates_to")
                rev_key = (t2["id"], t1["id"], "relates_to")
                if key not in seen and rev_key not in seen:
                    seen.add(key)
                    reason = (
                        f"Shares concepts ({', '.join(sorted(shared_concepts)[:2])})"
                        if shared_concepts
                        else "Synthesized from overlapping uploaded study material"
                    )
                    edges.append(
                        {
                            "source_topic_id": t1["id"],
                            "target_topic_id": t2["id"],
                            "relation_type": "relates_to",
                            "reason": reason,
                        }
                    )

    return edges


def _generate_edges_via_gemini(
    topics: List[Dict[str, Any]],
    sources_by_topic: Dict[str, List[Dict[str, Any]]],
    doc_names: Dict[str, str],
) -> List[Dict[str, Any]]:
    """Use Gemini to infer semantic prerequisite_of, relates_to, and applied_in edges."""
    if len(topics) < 2:
        return []

    topic_lines: List[str] = []
    valid_ids = {t["id"] for t in topics}
    for t in topics[:35]:
        docs = sorted(
            {
                doc_names.get(s.get("document_id", ""), "Note")
                for s in sources_by_topic.get(t["id"], [])
                if s.get("document_id")
            }
        )
        concepts = ", ".join((t.get("key_concepts") or [])[:5])
        topic_lines.append(
            f"- id={t['id']} | title={t['title']} | module_id={t.get('module_id')} "
            f"| order={t.get('sort_order', 1)} | concepts=[{concepts}] | docs=[{', '.join(docs)}]"
        )

    prompt = (
        "Analyze these study topics extracted from the student's uploaded materials and create "
        "a connected Knowledge Network.\n"
        "Return meaningful directed edges using ONLY the exact topic UUIDs provided:\n"
        "- prerequisite_of: source_topic_id is foundational and should be learned before target_topic_id.\n"
        "- relates_to: two topics share concepts or complement each other across modules/files.\n"
        "- applied_in: source_topic_id theory is applied practically in target_topic_id.\n"
        "Avoid self-loops and duplicate edges. Aim for 1 to 2 clear edges per topic.\n\n"
        "Topics:\n" + "\n".join(topic_lines)
    )

    parsed, _ = generate_structured_json(
        prompt=prompt,
        response_schema=KnowledgeGraphAI,
        system_instruction=(
            "You are a curriculum graph architect. Connect study topics into a clear dependency "
            "and concept network using only the provided topic IDs."
        ),
    )

    cleaned: List[Dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for edge in parsed.edges:
        src = edge.source_topic_id.strip()
        tgt = edge.target_topic_id.strip()
        rel = edge.relation_type.strip() if edge.relation_type in VALID_RELATIONS else "relates_to"
        if src not in valid_ids or tgt not in valid_ids or src == tgt:
            continue
        key = (src, tgt, rel)
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(
            {
                "source_topic_id": src,
                "target_topic_id": tgt,
                "relation_type": rel,
                "reason": (edge.reason or "").strip() or f"{rel.replace('_', ' ')} connection",
            }
        )
    return cleaned


def ensure_edges_for_user(
    user_id: str,
    force_refresh: bool = False,
) -> List[Dict[str, Any]]:
    """Return cached or freshly inferred knowledge edges for all topics of a user."""
    sb = get_supabase_client()
    topics = (
        sb.table("topics")
        .select("id, title, subject_id, module_id, sort_order, key_concepts")
        .eq("user_id", user_id)
        .order("sort_order")
        .execute()
        .data
        or []
    )
    if len(topics) < 2:
        return []

    fp = _topics_fingerprint(topics)
    cached = _graph_cache.get(user_id)
    if not force_refresh and cached and cached.get("fingerprint") == fp:
        return list(cached.get("edges") or [])

    sources = (
        sb.table("topic_document_sources")
        .select("topic_id, document_id")
        .eq("user_id", user_id)
        .execute()
        .data
        or []
    )
    sources_by_topic: Dict[str, List[Dict[str, Any]]] = {}
    for s in sources:
        if s.get("topic_id"):
            sources_by_topic.setdefault(s["topic_id"], []).append(s)

    docs = sb.table("documents").select("id, file_name, title").eq("user_id", user_id).execute().data or []
    doc_names = {d["id"]: d.get("file_name") or d.get("title") or d["id"] for d in docs}

    edges: List[Dict[str, Any]] = []
    try:
        edges = _generate_edges_via_gemini(topics, sources_by_topic, doc_names)
    except Exception:
        edges = []

    if not edges:
        edges = _build_fallback_edges(topics, sources_by_topic)

    _graph_cache[user_id] = {"fingerprint": fp, "edges": edges}
    _persist_graph_cache()
    return edges


def get_connected_neighbor_summary(user_id: str, topic_id: str) -> str:
    """Return a concise text summary of prerequisite and related topics for Tutor context."""
    sb = get_supabase_client()
    topics = (
        sb.table("topics")
        .select("id, title, description")
        .eq("user_id", user_id)
        .execute()
        .data
        or []
    )
    topic_map = {t["id"]: t for t in topics}
    cached = _graph_cache.get(user_id)
    edges = (cached or {}).get("edges") or []
    if not edges:
        return ""

    lines: List[str] = []
    for e in edges:
        if e["target_topic_id"] == topic_id and e["source_topic_id"] in topic_map:
            src = topic_map[e["source_topic_id"]]
            lines.append(
                f"- Prerequisite/Source: {src['title']} ({e['relation_type']}): {e.get('reason', '')}"
            )
        elif e["source_topic_id"] == topic_id and e["target_topic_id"] in topic_map:
            tgt = topic_map[e["target_topic_id"]]
            lines.append(
                f"- Leads to / Relates to: {tgt['title']} ({e['relation_type']}): {e.get('reason', '')}"
            )
    return "\n".join(lines[:6])


def get_knowledge_graph(
    user_id: str,
    module_id: Optional[str] = None,
    subject_id: Optional[str] = None,
    force_refresh: bool = False,
) -> Dict[str, Any]:
    """Return nodes, edges, and graph-aware 'What to Learn Next' recommendations."""
    sb = get_supabase_client()

    topics = (
        sb.table("topics")
        .select("id, title, description, difficulty, subject_id, module_id, sort_order, key_concepts")
        .eq("user_id", user_id)
        .order("sort_order")
        .execute()
        .data
        or []
    )
    if not topics:
        return {
            "nodes": [],
            "edges": [],
            "next_up": [],
            "stats": {"total_topics": 0, "total_edges": 0, "mastered_count": 0},
        }

    subjects = sb.table("subjects").select("id, name").eq("user_id", user_id).execute().data or []
    modules = sb.table("modules").select("id, title").eq("user_id", user_id).execute().data or []
    subj_map = {s["id"]: s["name"] for s in subjects}
    mod_map = {m["id"]: m["title"] for m in modules}

    mastery_rows = (
        sb.table("topic_mastery")
        .select("topic_id, topic, status, mastery_score")
        .eq("user_id", user_id)
        .execute()
        .data
        or []
    )
    mastery_by_tid: Dict[str, Dict[str, Any]] = {}
    mastery_by_title: Dict[str, Dict[str, Any]] = {}
    for m in mastery_rows:
        if m.get("topic_id"):
            mastery_by_tid[m["topic_id"]] = m
        if m.get("topic"):
            mastery_by_title[m["topic"].strip().lower()] = m

    sources = (
        sb.table("topic_document_sources")
        .select("topic_id, document_id")
        .eq("user_id", user_id)
        .execute()
        .data
        or []
    )
    docs = sb.table("documents").select("id, file_name, title").eq("user_id", user_id).execute().data or []
    doc_names = {d["id"]: d.get("file_name") or d.get("title") or d["id"] for d in docs}

    docs_by_topic: Dict[str, List[str]] = {}
    for s in sources:
        tid = s.get("topic_id")
        did = s.get("document_id")
        if tid and did:
            name = doc_names.get(did, did)
            docs_by_topic.setdefault(tid, [])
            if name not in docs_by_topic[tid]:
                docs_by_topic[tid].append(name)

    all_edges = ensure_edges_for_user(user_id, force_refresh=force_refresh)

    # Filter topics when scoped to a module or subject
    if module_id:
        scoped_topics = [t for t in topics if t.get("module_id") == module_id]
    elif subject_id:
        scoped_topics = [t for t in topics if t.get("subject_id") == subject_id]
    else:
        scoped_topics = topics

    scoped_ids = {t["id"] for t in scoped_topics}
    scoped_edges = [
        e for e in all_edges
        if e["source_topic_id"] in scoped_ids and e["target_topic_id"] in scoped_ids
    ]

    # Build mastery lookup and prerequisite adjacency
    node_status: Dict[str, str] = {}
    node_score: Dict[str, float] = {}
    for t in topics:
        m = mastery_by_tid.get(t["id"]) or mastery_by_title.get(t["title"].strip().lower())
        if m:
            raw_status = m.get("status") or "not_started"
            st = "mastered" if raw_status in ("completed", "mastered") else ("learning" if raw_status == "learning" else "weak")
            sc = 100.0 if st == "mastered" else float(m.get("mastery_score") or 0)
        else:
            st = "not_started"
            sc = 0.0
        node_status[t["id"]] = st
        node_score[t["id"]] = sc

    prereqs_of: Dict[str, List[str]] = {}
    for e in scoped_edges:
        if e["relation_type"] == "prerequisite_of":
            prereqs_of.setdefault(e["target_topic_id"], []).append(e["source_topic_id"])

    # Determine "What to Learn Next"
    next_up: List[Dict[str, Any]] = []
    next_ids: set[str] = set()
    topic_by_id = {t["id"]: t for t in scoped_topics}

    # Priority 1: Weak topics whose prerequisites are mastered (or have none)
    # Priority 2: Prerequisite topic that is blocking a weak topic
    for t in scoped_topics:
        tid = t["id"]
        st = node_status[tid]
        if st == "weak":
            unmastered_prereqs = [p for p in prereqs_of.get(tid, []) if node_status.get(p) != "mastered"]
            if unmastered_prereqs:
                prereq_id = unmastered_prereqs[0]
                if prereq_id not in next_ids and prereq_id in topic_by_id:
                    next_ids.add(prereq_id)
                    next_up.append(
                        {
                            "topic_id": prereq_id,
                            "title": topic_by_id[prereq_id]["title"],
                            "reason": f"Prerequisite for '{t['title']}' (currently weak)",
                            "priority": 1,
                        }
                    )
            elif tid not in next_ids:
                next_ids.add(tid)
                next_up.append(
                    {
                        "topic_id": tid,
                        "title": t["title"],
                        "reason": "Weak topic with prerequisites met — ideal for Agentic Tutor",
                        "priority": 1,
                    }
                )

    # Priority 3: Ready-to-learn topics whose prerequisites are mastered
    for t in scoped_topics:
        tid = t["id"]
        if tid in next_ids or node_status[tid] == "mastered":
            continue
        prereqs = prereqs_of.get(tid, [])
        if all(node_status.get(p) == "mastered" for p in prereqs):
            next_ids.add(tid)
            next_up.append(
                {
                    "topic_id": tid,
                    "title": t["title"],
                    "reason": (
                        "All prerequisites mastered — ready to learn next"
                        if prereqs
                        else "Foundational topic — great starting point"
                    ),
                    "priority": 2,
                }
            )

    if not next_up:
        for t in scoped_topics:
            if node_status[t["id"]] != "mastered":
                next_up.append(
                    {
                        "topic_id": t["id"],
                        "title": t["title"],
                        "reason": "Continue building mastery in this module",
                        "priority": 3,
                    }
                )
                next_ids.add(t["id"])
                break

    nodes = [
        {
            "id": t["id"],
            "title": t["title"],
            "description": t.get("description") or "",
            "difficulty": t.get("difficulty") or "medium",
            "subject_name": subj_map.get(t.get("subject_id"), "General"),
            "module_name": mod_map.get(t.get("module_id"), ""),
            "status": node_status[t["id"]],
            "mastery_score": round(node_score[t["id"]]),
            "key_concepts": (t.get("key_concepts") or [])[:5],
            "source_documents": docs_by_topic.get(t["id"], []),
            "is_recommended_next": t["id"] in next_ids,
        }
        for t in scoped_topics
    ]

    mastered_count = sum(1 for n in nodes if n["status"] == "mastered")
    return {
        "nodes": nodes,
        "edges": scoped_edges,
        "next_up": next_up[:3],
        "stats": {
            "total_topics": len(nodes),
            "total_edges": len(scoped_edges),
            "mastered_count": mastered_count,
        },
    }
