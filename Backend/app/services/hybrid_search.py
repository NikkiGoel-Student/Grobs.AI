import logging
from typing import List, Dict, Any, Optional
import numpy as np
from sqlalchemy.orm import Session
from sqlalchemy import text
from app.models.jobs import Job
from app.integrations.vector_db import vector_db_service
from app.services.llm_service import LLMService

logger = logging.getLogger(__name__)

class HybridSearchService:
    """
    Hybrid Search Engine combining BM25 (via Postgres Full-Text Search) 
    and Vector Similarity (via ChromaDB) using Reciprocal Rank Fusion (RRF).
    """

    def __init__(self, db: Session):
        self.db = db
        self.llm_service = LLMService()

    async def search(self, query: str, limit: int = 20, k: int = 60) -> List[Dict[str, Any]]:
        """
        Execute hybrid search using RRF.
        score = sum(1 / (k + rank))
        """
        # 1. Get Vector Search Results
        vector_results = await self._get_vector_results(query, limit * 2)
        
        # 2. Get BM25 Results (Postgres FTS)
        bm25_results = self._get_bm25_results(query, limit * 2)
        
        # 3. Apply Reciprocal Rank Fusion
        scores = {}
        
        # Process vector results
        for rank, res in enumerate(vector_results):
            job_id = res["id"]
            scores[job_id] = scores.get(job_id, 0) + 1 / (k + rank + 1)
            
        # Process BM25 results
        for rank, res in enumerate(bm25_results):
            job_id = res["id"]
            scores[job_id] = scores.get(job_id, 0) + 1 / (k + rank + 1)
            
        # 4. Sort and get top jobs
        sorted_job_ids = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:limit]
        
        # 5. Hydrate jobs from DB
        final_jobs = []
        for job_id, score in sorted_job_ids:
            job = self.db.query(Job).filter(Job.id == job_id).first()
            if job:
                job_dict = self._to_dict(job)
                job_dict["hybrid_score"] = score
                final_jobs.append(job_dict)
                
        return final_jobs

    JOBS_COLLECTION = "jobs"

    async def _get_vector_results(self, query: str, limit: int) -> List[Dict[str, Any]]:
        """Get semantic search results from the vector store ("jobs" collection)."""
        from starlette.concurrency import run_in_threadpool

        try:
            results = await run_in_threadpool(
                vector_db_service.similarity_search, self.JOBS_COLLECTION, query, limit
            )
            out = []
            for res in results or []:
                try:
                    out.append({"id": int(res.id), "score": res.score})
                except (TypeError, ValueError):
                    continue
            return out
        except Exception as e:
            # An empty / missing collection is normal until jobs are indexed; keyword search still runs
            logger.debug(f"Vector search unavailable: {e}")
            return []

    def _get_bm25_results(self, query: str, limit: int) -> List[Dict[str, Any]]:
        """Keyword search: Postgres full-text search, or a portable keyword match elsewhere (SQLite)."""
        if not query or not query.strip():
            return []
        try:
            if self.db.get_bind().dialect.name == "postgresql":
                sql = text("""
                    SELECT id, ts_rank_cd(doc, q) AS rank
                    FROM jobs,
                         to_tsvector('english', coalesce(title, '') || ' ' || coalesce(description, '')) AS doc,
                         plainto_tsquery('english', :query) AS q
                    WHERE doc @@ q
                    ORDER BY rank DESC
                    LIMIT :limit
                """)
                results = self.db.execute(sql, {"query": query, "limit": limit}).fetchall()
                return [{"id": res.id, "score": float(res.rank)} for res in results]
            return self._keyword_match(query, limit)
        except Exception as e:
            logger.error(f"Keyword search failed: {e}")
            self.db.rollback()
            return []

    def _keyword_match(self, query: str, limit: int) -> List[Dict[str, Any]]:
        """Rank jobs by how many query terms appear in the title (weighted) or description."""
        import re
        from sqlalchemy import or_

        terms = list(dict.fromkeys(t for t in re.findall(r"[a-z0-9+#.]{2,}", query.lower())))[:20]
        if not terms:
            return []
        conditions = []
        for t in terms:
            pattern = f"%{t}%"
            conditions.append(Job.title.ilike(pattern))
            conditions.append(Job.description.ilike(pattern))
        candidates = (
            self.db.query(Job.id, Job.title, Job.description)
            .filter(or_(*conditions))
            .limit(500)
            .all()
        )
        scored = []
        for job_id, title, description in candidates:
            title_l, desc_l = (title or "").lower(), (description or "").lower()
            score = sum(2.0 if t in title_l else 0.0 for t in terms) + sum(1.0 for t in terms if t in desc_l)
            if score:
                scored.append({"id": job_id, "score": score})
        scored.sort(key=lambda r: r["score"], reverse=True)
        return scored[:limit]

    def _to_dict(self, job: Job) -> Dict[str, Any]:
        return {
            "id": job.id,
            "title": job.title,
            "company": job.company,
            "location": job.location,
            "match_score": job.match_score,
            "job_type": job.job_type,
            "description": job.description,
            "is_ghost_job": job.is_ghost_job,
            "created_at": job.created_at
        }
