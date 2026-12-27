from typing import List, Dict, Any
import json
import logging

from llama_index.core.indices.property_graph import (
    VectorContextRetriever,
    LLMSynonymRetriever,
    PropertyGraphIndex
)

from backend.graph_ingestion.stores import get_neo4j_graph_store, get_chroma_vector_store, get_llm
from backend.graph_ingestion.embedding_wrapper import LangChainEmbeddingWrapper
from backend.services.chroma_service import ChromaService
from backend.graph_retrieval.multi_hop import MultiHopGraphRetriever, TraversalStrategy
from backend.core.config import settings
from neo4j import GraphDatabase

logger = logging.getLogger(__name__)


from backend.core.metadata_filters import metadata_matches


def contextualize_graph_result(content: str, metadata: Dict[str, Any]) -> str:
    """Attach persisted evidence chunks to an entity result for grounded generation."""
    description = metadata.get("description", "")
    raw_chunks = metadata.get("parent_context_chunks_json", "")
    try:
        chunks = json.loads(raw_chunks) if isinstance(raw_chunks, str) else raw_chunks
    except (TypeError, json.JSONDecodeError):
        chunks = []
    evidence = [f"[{c.get('chunk_id', 'graph-context')}] {c.get('text', '')}" for c in chunks[:3] if c.get("text")]
    sections = [part for part in (description, content, "\n".join(evidence)) if part]
    return "\n\n".join(sections)

class ComposedGraphRetriever:
    """
    Composed retriever for the hybrid RAG system using PropertyGraphIndex.
    Combines vector search and synonym-expansion graph traversal.
    """
    def __init__(
        self,
        use_cypher: bool = False,
        neo4j_driver: Any = None,
        max_hops: int = 3,
        traversal_strategy: TraversalStrategy | str = TraversalStrategy.BFS,
    ):
        if use_cypher:
            raise ValueError(
                "Text-to-Cypher is disabled until validated, bounded read-only execution is available"
            )
        self.chroma_service = ChromaService()
        self.embed_model = LangChainEmbeddingWrapper(self.chroma_service.embeddings)
        self.graph_store = get_neo4j_graph_store()
        self.vector_store = get_chroma_vector_store()
        self.llm = get_llm()
        self._owns_driver = neo4j_driver is None
        self.neo4j_driver = neo4j_driver or GraphDatabase.driver(
            settings.NEO4J_URI,
            auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD),
        )
        self.multi_hop_retriever = MultiHopGraphRetriever(
            self.neo4j_driver, max_hops=max_hops, strategy=traversal_strategy
        )

    def _scoped_results(self, results: List[Dict[str, Any]], filters: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Rehydrate scoped evidence; entity descriptions can mix source documents."""
        candidates = {}
        for result in results:
            metadata = result.get("metadata") or {}
            ids = metadata.get("parent_context_chunk_ids") or [result.get("id")]
            for chunk_id in ids:
                if chunk_id:
                    candidates.setdefault(str(chunk_id), result)
        if not candidates:
            return []
        collection = self.chroma_service.get_or_create_collection()
        scoped = {}
        ids = list(candidates)
        for offset in range(0, len(ids), 64):
            payload = collection.get(ids=ids[offset:offset + 64], where=filters,
                                     include=["documents", "metadatas"])
            for chunk_id, content, metadata in zip(payload["ids"], payload["documents"], payload["metadatas"]):
                if content and metadata_matches(metadata, filters):
                    scoped[chunk_id] = {"id": chunk_id, "content": content, "metadata": metadata,
                                        "score": candidates[chunk_id].get("score", 1.0), "source": "graph"}
        return [scoped[chunk_id] for chunk_id in ids if chunk_id in scoped]

    def retrieve(
        self,
        query: str,
        n_results: int = 10,
        max_hops: int = 3,
        traversal_strategy: TraversalStrategy | str = TraversalStrategy.BFS,
        community_id: str | None = None,
        filters: Dict[str, Any] | None = None,
    ) -> List[Dict[str, Any]]:
        results, _ = self.retrieve_with_diagnostics(
            query=query,
            n_results=n_results,
            max_hops=max_hops,
            traversal_strategy=traversal_strategy,
            community_id=community_id,
            filters=filters,
        )
        return results

    def retrieve_with_diagnostics(
        self,
        query: str,
        n_results: int = 10,
        max_hops: int = 3,
        traversal_strategy: TraversalStrategy | str = TraversalStrategy.BFS,
        community_id: str | None = None,
        filters: Dict[str, Any] | None = None,
    ) -> tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """
        Retrieve graph context together with bounded traversal diagnostics.
        """
        diagnostics: Dict[str, Any] = {
            "traversal_failure": None,
            "base_candidate_count": 0,
        }
        try:
            # Initialize index from existing store configuration
            index = PropertyGraphIndex.from_existing(
                property_graph_store=self.graph_store,
                vector_store=self.vector_store,
                embed_model=self.embed_model,
                llm=self.llm
            )
            
            # Setup sub retrievers
            vector_retriever = VectorContextRetriever(
                graph_store=self.graph_store,
                vector_store=self.vector_store,
                embed_model=self.embed_model,
                similarity_top_k=n_results
            )
            
            synonym_retriever = LLMSynonymRetriever(
                graph_store=self.graph_store,
                llm=self.llm,
                limit=n_results * 2
            )
            
            sub_retrievers = [vector_retriever, synonym_retriever]
            
            # Compose retrievers
            retriever = index.as_retriever(sub_retrievers=sub_retrievers)
            
            # Run retrieval
            results = retriever.retrieve(query)
            
            # Format and deduplicate results
            formatted_results = []
            seen_contents = set()
            for r in results:
                metadata = r.node.metadata or {}
                content = contextualize_graph_result(r.node.get_content(), metadata)
                if not content.strip():
                    continue
                if content not in seen_contents:
                    seen_contents.add(content)
                    
                    # Convert LlamaIndex NodeWithScore to our project standard dictionary format
                    formatted_results.append({
                        "id": r.node.node_id,
                        "content": content,
                        "metadata": metadata,
                        "score": r.score if r.score is not None else 1.0,
                        "source": "graph"
                    })
            unfiltered_count = len(formatted_results)
            seed_results = formatted_results
            if filters:
                formatted_results = self._scoped_results(formatted_results, filters)
                allowed_ids = {result["id"] for result in formatted_results}
                seed_results = [result for result in seed_results if allowed_ids.intersection(
                    (result.get("metadata") or {}).get("parent_context_chunk_ids") or [result.get("id")])]
            diagnostics["base_candidate_count"] = len(formatted_results)
            diagnostics["metadata_filter_removed"] = max(0, unfiltered_count - len(formatted_results))
                    
            seed_ids = []
            for result in seed_results:
                metadata = result["metadata"]
                for key in ("id", "name", "entity_id", "vector_source_id"):
                    if metadata.get(key):
                        seed_ids.append(str(metadata[key]))
            try:
                traversal_results = self.multi_hop_retriever.retrieve(
                    query=query,
                    n_results=n_results,
                    max_hops=max_hops,
                    strategy=traversal_strategy,
                    seed_node_ids=seed_ids,
                    community_id=community_id,
                    diagnostics=diagnostics,
                )
            except Exception as exc:
                logger.warning("Multi-hop traversal failed; returning composed base results: %s", exc)
                diagnostics["traversal_failure"] = "graph_traversal_unavailable"
                traversal_results = []
            traversal_count = len(traversal_results)
            if filters:
                traversal_results = self._scoped_results(traversal_results, filters)
            diagnostics["traversal_candidate_count"] = len(traversal_results)
            diagnostics["metadata_filter_removed"] = (
                diagnostics.get("metadata_filter_removed", 0)
                + max(0, traversal_count - len(traversal_results))
            )
            traversal_limit = min(len(traversal_results), max(1, n_results // 2))
            base_limit = max(0, n_results - traversal_limit)
            results = [*formatted_results[:base_limit], *traversal_results[:traversal_limit]]
            diagnostics["returned_candidate_count"] = len(results)
            return results, diagnostics
            
        except Exception as e:
            logger.error("Error during composed graph retrieval: %s", e)
            diagnostics["retrieval_failure"] = "graph_retrieval_unavailable"
            return [], diagnostics
        finally:
            if filters:
                diagnostics.pop("seed_node_ids", None)

    def close(self) -> None:
        if self._owns_driver:
            self.neo4j_driver.close()
