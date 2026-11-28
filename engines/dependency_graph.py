from typing import List, Dict, Any
import networkx as nx
from config import EDGE_SIMILARITY_THRESHOLD
from engines.nlp_processor import cosine_similarity, compute_entity_jaccard


def build_dependency_edges(
    clauses: List[Dict[str, Any]],
    threshold: float = EDGE_SIMILARITY_THRESHOLD
) -> List[Dict[str, Any]]:
    edges: List[Dict[str, Any]] = []
    n = len(clauses)

    for i in range(n):
        for j in range(i + 1, n):
            c_a = clauses[i]
            c_b = clauses[j]

            if (
                c_a["document_id"] == c_b["document_id"]
                and c_a["section_title"] == c_b["section_title"]
            ):
                continue

            sem_score = cosine_similarity(c_a["embedding"], c_b["embedding"])
            ent_res = compute_entity_jaccard(
                c_a.get("entities_json", {}),
                c_b.get("entities_json", {})
            )
            ent_score = ent_res["score"]
            edge_weight = round((0.80 * sem_score) + (0.20 * ent_score), 4)

            if edge_weight >= threshold:
                edges.append({
                    "source_clause_id": c_a["id"],
                    "target_clause_id": c_b["id"],
                    "semantic_score": round(sem_score, 4),
                    "entity_overlap": round(ent_score, 4),
                    "edge_weight": edge_weight,
                    "shared_entities": ent_res["shared"],
                })

    return edges


def construct_networkx_graph(
    clauses: List[Dict[str, Any]],
    edges: List[Dict[str, Any]]
) -> nx.Graph:
    graph = nx.Graph()

    for c in clauses:
        graph.add_node(
            c["id"],
            clause_ref=c["clause_ref"],
            document_id=c["document_id"],
            filename=c.get("filename", "Unknown"),
            department=c.get("department", "General"),
            section_title=c["section_title"],
            page_number=c["page_number"],
            clause_text=c["clause_text"],
            entities=c.get("entities_json", {}),
        )

    for e in edges:
        if graph.has_node(e["source_clause_id"]) and graph.has_node(e["target_clause_id"]):
            graph.add_edge(
                e["source_clause_id"],
                e["target_clause_id"],
                weight=e["edge_weight"],
                semantic_score=e["semantic_score"],
                entity_overlap=e["entity_overlap"],
                shared_entities=e.get("shared_entities", []),
            )

    centrality = nx.degree_centrality(graph) if len(graph.nodes) > 1 else {}
    for node_id in graph.nodes:
        graph.nodes[node_id]["centrality"] = round(centrality.get(node_id, 0.0), 4)

    return graph