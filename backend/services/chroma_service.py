"""
ChromaDB Service for Vector Storage
"""
import logging

import chromadb
from chromadb.config import Settings as ChromaSettings
from typing import List, Dict, Any, Optional
from langchain_openai import OpenAIEmbeddings
from backend.core.config import settings

logger = logging.getLogger(__name__)


class VectorChannelUnavailable(RuntimeError):
    """Vector retrieval could not reach the vector store."""


class ChromaService:
    """Service for interacting with ChromaDB"""
    
    def __init__(self):
        """Initialize ChromaDB client"""
        self.client = chromadb.HttpClient(
            host=settings.CHROMA_HOST,
            port=settings.CHROMA_PORT,
            settings=ChromaSettings(anonymized_telemetry=False)
        )
        openai_key = settings.EMBEDDING_API_KEY or settings.OPENAI_API_KEY
        kw = {"openai_api_key": openai_key, "model": settings.EMBEDDING_MODEL}
        if settings.EMBEDDING_BASE_URL:
            kw["base_url"] = settings.EMBEDDING_BASE_URL
        elif not settings.EMBEDDING_API_KEY and openai_key and (openai_key.startswith("sk-or-") or "openrouter" in openai_key):
            kw["base_url"] = "https://openrouter.ai/api/v1"
        self.embeddings = OpenAIEmbeddings(**kw)
        self.collection_name = settings.CHROMA_COLLECTION_NAME

    def close(self) -> None:
        """Release the shared Chroma HTTP client and its connection pool."""
        close_client = getattr(self.client, "close", None)
        if callable(close_client):
            close_client()
    
    def get_or_create_collection(self):
        """Get or create the collection"""
        return self.client.get_or_create_collection(
            name=self.collection_name,
            metadata={"description": "KineticGraph-Vectra document embeddings"}
        )
    
    async def add_documents(
        self,
        texts: List[str],
        metadatas: List[Dict[str, Any]],
        ids: List[str]
    ) -> bool:
        """
        Add documents to ChromaDB
        
        Args:
            texts: List of text chunks
            metadatas: List of metadata dictionaries
            ids: List of unique IDs
            
        Returns:
            Success status
        """
        if not (len(texts) == len(metadatas) == len(ids)):
            raise ValueError("texts, metadatas and ids must have equal lengths")
        if len(ids) != len(set(ids)):
            raise ValueError("chunk IDs must be unique within one document")
        try:
            collection = self.get_or_create_collection()
            for start in range(0, len(texts), settings.CHROMA_UPSERT_BATCH_SIZE):
                end = start + settings.CHROMA_UPSERT_BATCH_SIZE
                batch_texts = texts[start:end]
                embeddings = self.embeddings.embed_documents(batch_texts)
                collection.upsert(
                    embeddings=embeddings,
                    documents=batch_texts,
                    metadatas=metadatas[start:end],
                    ids=ids[start:end],
                )
            
            return True
        except Exception as e:
            logger.exception("Failed to add documents to ChromaDB")
            return False
    
    async def similarity_search(
        self,
        query: str,
        n_results: int = 10,
        filters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Perform similarity search
        
        Args:
            query: Query text
            n_results: Number of results to return
            filters: Optional metadata filters
            
        Returns:
            List of results with documents, metadata, and distances
        """
        try:
            collection = self.get_or_create_collection()
            
            # Generate query embedding
            query_embedding = self.embeddings.embed_query(query)
            
            # Search
            results = collection.query(
                query_embeddings=[query_embedding],
                n_results=n_results,
                where=filters if filters else None,
                include=["documents", "metadatas", "distances", "embeddings"]
            )
            
            # Format results
            formatted_results = []
            if results and results['documents'] and len(results['documents']) > 0:
                for i, doc in enumerate(results['documents'][0]):
                    metadata = results['metadatas'][0][i]
                    stored_ids = results.get('ids') or []
                    stored_id = (
                        stored_ids[0][i]
                        if stored_ids and stored_ids[0]
                        else metadata.get('chunk_id') or metadata.get('id')
                    )
                    formatted_results.append({
                        'id': stored_id,
                        'content': doc,
                        'metadata': metadata,
                        'distance': results['distances'][0][i],
                        'score': 1 / (1 + results['distances'][0][i]),  # Convert distance to score
                        'source': 'vector',
                        # Internal retrieval signal used for near-duplicate
                        # filtering; it is not copied into generation metadata.
                        'embedding': results['embeddings'][0][i],
                    })
            
            return formatted_results
            
        except Exception as exc:
            logger.exception("ChromaDB similarity search failed")
            raise VectorChannelUnavailable("vector channel unavailable") from exc
    
    def delete_collection(self):
        """Delete the collection (useful for testing)"""
        try:
            self.client.delete_collection(name=self.collection_name)
            return True
        except Exception:
            return False
    
    def get_collection_count(self) -> int:
        """Get the number of documents in the collection"""
        try:
            collection = self.get_or_create_collection()
            return collection.count()
        except Exception:
            return 0
