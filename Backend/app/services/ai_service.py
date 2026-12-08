"""
AI Service — orchestrates LLMClient + VectorRetriever for chat queries.
"""

from __future__ import annotations
from datetime import datetime, timezone

from app.ai.llm import llm_client
from app.ai.rag import vector_retriever
from app.ai.prompt import CAREER_ASSISTANT_SYSTEM_PROMPT, RAG_SYSTEM_PROMPT
from app.schemas.chat import ChatMessage, ChatResponse
from app.schemas.rag import RAGRequest, RAGResponse, RetrievedDocument


class AIService:
    @staticmethod
    def _build_live_apps_context() -> str:
        """Build a concise live summary of the user's applications and exams."""
        try:
            from app.api.v1.routes.items import _load_apps
            apps = _load_apps()
            if not apps:
                return ""
            lines = ["## User's Live Job Applications & Exam Schedule"]
            for a in apps:
                jid = a.get("job_id") or "TBA"
                org = a.get("organization_name") or "Unknown"
                post = a.get("post_name") or "Officer"
                status = a.get("status") or "Submitted"
                roll = a.get("roll_number") or "N/A"
                ex_date = a.get("exam_date") or (a.get("examinations") or [{}])[0].get("exam_date") or ""
                ex_time = a.get("exam_time") or ""
                center = a.get("center_name") or (a.get("examinations") or [{}])[0].get("center_name") or ""
                line = f"- {org} | {post} (Job #{jid}) | Status: {status} | Roll: {roll}"
                if ex_date:
                    line += f" | Exam: {ex_date} {ex_time}".strip()
                if center:
                    line += f" | Center: {center}"
                lines.append(line)
            return "\n".join(lines)
        except Exception:
            return ""

    async def handle_chat_query(
        self, messages: list[ChatMessage], session_id: str = ""
    ) -> ChatResponse:
        user_text = ""
        for m in reversed(messages):
            if m.role == "user":
                user_text = m.content
                break

        # Inject today's date and live application context
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        live_ctx = self._build_live_apps_context()
        system_prompt = (
            f"{CAREER_ASSISTANT_SYSTEM_PROMPT}\n\n{live_ctx}"
            if live_ctx
            else CAREER_ASSISTANT_SYSTEM_PROMPT
        )
        dated_messages = [
            {"role": "user", "content": f"[Today: {today}] {user_text}"}
        ]

        response_text = await llm_client.generate_response(
            messages=dated_messages,
            system_prompt=system_prompt,
        )

        model_used = (
            f"ollama:{llm_client.last_model}"
            if llm_client.has_ollama and llm_client.last_model
            else ("openai" if llm_client.has_api else "rule-based")
        )
        return ChatResponse(
            response=response_text,
            session_id=session_id or "local",
            model=model_used,
            tokens_used=None,
        )

    async def handle_rag_query(self, request: RAGRequest) -> RAGResponse:
        context = vector_retriever.build_context(request.query, top_k=request.top_k)
        raw_docs = vector_retriever.query(request.query, top_k=request.top_k)

        rag_prompt = (
            f"{RAG_SYSTEM_PROMPT}\n\n"
            f"## Context\n{context}\n\n"
            f"## Question\n{request.query}"
        )

        answer = await llm_client.generate_response(
            messages=[{"role": "user", "content": request.query}],
            system_prompt=rag_prompt,
        )

        retrieved = [
            RetrievedDocument(
                id=d["id"],
                title=d["title"],
                content=d["content"],
                score=d["score"],
                metadata=d["metadata"],
            )
            for d in raw_docs
        ]

        return RAGResponse(
            answer=answer,
            retrieved_documents=retrieved,
            query=request.query,
        )


ai_service = AIService()
