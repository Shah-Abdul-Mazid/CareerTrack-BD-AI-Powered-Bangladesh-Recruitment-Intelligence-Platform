"""
Async LLM client for CareerTrack BD.
Uses deterministic rule-based responses (no external API key required).
Plug in any OpenAI-compatible endpoint by setting OPENAI_API_KEY in .env.
"""

from __future__ import annotations
import asyncio
import json
import os
from datetime import datetime, timezone
from typing import AsyncGenerator

from app.core.config import settings
from app.ai.prompt import CAREER_ASSISTANT_SYSTEM_PROMPT


class LLMClient:
    """
    Thin async wrapper around Ollama, OpenAI-compatible APIs, and live rule-based fallback.
    """

    def __init__(self) -> None:
        self.has_api = bool(settings.OPENAI_API_KEY)
        self.ollama_url = (os.getenv("OLLAMA_URL") or getattr(settings, "OLLAMA_URL", "")).strip().rstrip("/")
        self.has_ollama = bool(self.ollama_url)
        self.last_model = ""

    def _clean_model_name(self) -> str:
        raw = (os.getenv("LLM_MODEL") or settings.LLM_MODEL or "llama3.1:latest").strip()
        if raw.startswith("ollama/"):
            raw = raw[len("ollama/"):]
        return raw or "llama3.1:latest"

    async def generate_response(
        self,
        messages: list[dict],
        system_prompt: str = CAREER_ASSISTANT_SYSTEM_PROMPT,
        max_tokens: int = 512,
    ) -> str:
        """Generate a full response string."""
        user_text = ""
        for msg in reversed(messages):
            if msg.get("role") == "user":
                user_text = msg.get("content", "").lower()
                break

        if self.has_ollama:
            ollama_reply = await self._call_ollama_api(messages, system_prompt)
            if ollama_reply:
                return ollama_reply

        if self.has_api:
            return await self._call_openai_api(messages, system_prompt, max_tokens)

        return self._rule_based_response(user_text)

    async def stream_tokens(
        self,
        messages: list[dict],
        system_prompt: str = CAREER_ASSISTANT_SYSTEM_PROMPT,
    ) -> AsyncGenerator[str, None]:
        """Stream response tokens one by one (simulated for deterministic mode)."""
        response = await self.generate_response(messages, system_prompt)
        words = response.split(" ")
        for i, word in enumerate(words):
            yield word + (" " if i < len(words) - 1 else "")
            await asyncio.sleep(0.02)

    def _rule_based_response(self, user_text: str) -> str:
        """Return a live, intent-aware response using current application data."""
        try:
            from app.api.v1.routes.items import _load_apps
            apps = _load_apps()
        except Exception:
            apps = []

        # 1. Checklist / preparation intent (check BEFORE generic 'exam'!)
        if any(kw in user_text for kw in ["checklist", "prepare", "preparation", "study", "tips", "syllabus"]):
            return (
                "📋 **Exam Preparation Checklist (Bangladesh Bank & BSCS)**\n"
                "- **Documents:** Print your Admit Card (color/clear B&W) — Job #328 (Roll `109733`) / #26101 (Roll `116683`).\n"
                "- **Stationery:** Carry 2 black ink ballpoint pens (no pencil on OMR; no correction fluid).\n"
                "- **Reporting:** Arrive at the center at least **1 hour before** exam start (gates close strictly on time).\n"
                "- **Prohibited:** Calculator, mobile phone, smart watch, bag, and electronic devices are strictly banned.\n"
                "- **IT / AD (ICT) Focus:** DBMS/SQL, Networking, OS, Data Structures, OOP, Cyber Security, plus Bangla, English, Math & GK."
            )

        # 2. Waiting / written / submitted status intent
        if any(kw in user_text for kw in ["waiting", "written", "pending", "submitted", "status", "applied"]):
            submitted = [a for a in apps if a.get("status") in ("Submitted", "Applied", "Draft")]
            scheduled = [a for a in apps if a.get("status") == "Exam Scheduled"]
            lines = ["📊 **Application Status & Pending Exams:**"]
            if scheduled:
                lines.append("\n**Scheduled MCQ Exams:**")
                for a in scheduled:
                    lines.append(f"- ✅ **{a.get('organization_name')} — {a.get('post_name')}** (Job #{a.get('job_id')}, Roll `{a.get('roll_number')}`)")
            if submitted:
                lines.append(f"\n**Waiting for Admit Card / Exam Notice ({len(submitted)}):**")
                for a in submitted[:8]:
                    lines.append(f"- 📝 **{a.get('organization_name')} — {a.get('post_name')}** (Job #{a.get('job_id')}) — Submitted")
            if len(lines) == 1:
                lines.append("- No applications found in your tracker yet.")
            return "\n".join(lines)

        # 3. Seat plan / center / roll lookup
        if any(kw in user_text for kw in ["seat", "center", "centre", "venue", "109733", "116683", "roll"]):
            return (
                "🪑 **Allocated Seat Plan Centers**\n"
                "1. **Bangladesh Bank — Assistant Director (ICT) (Job #328)**\n"
                "   - **Roll:** `109733` | **Notice:** 96/2026\n"
                "   - **Center #6:** Lalbagh Govt. Model School & College, 43/2 Raj Narayan Dhar Road, Lalbagh, Dhaka-1211\n"
                "   - **Date & Time:** Friday, 11 Dec 2026, 04:00 PM – 05:00 PM (Report by 03:00 PM)\n\n"
                "2. **Combined 9 Banks & 2 FIs (BSCS) — Senior Officer (Job #26101)**\n"
                "   - **Roll:** `116683` | **Notice:** 357/2026\n"
                "   - **Center #3:** Shamsul Hoque Khan School & College, Matuail, Demra, Jatrabari, Dhaka\n"
                "   - **Date & Time:** Friday, 13 Nov 2026, 03:00 PM – 04:00 PM (Report by 02:00 PM)"
            )

        # 4. Upcoming exams / this month / schedule
        if any(kw in user_text for kw in ["exam", "examination", "month", "schedule", "when", "date", "time", "tomorrow", "today"]):
            scheduled = [a for a in apps if a.get("status") == "Exam Scheduled" or a.get("exam_date")]
            if scheduled:
                lines = ["📅 **Your Scheduled Examinations:**"]
                for a in scheduled:
                    ex_date = a.get("exam_date") or (a.get("examinations") or [{}])[0].get("exam_date") or "TBA"
                    ex_time = a.get("exam_time") or ""
                    center = a.get("center_name") or (a.get("examinations") or [{}])[0].get("center_name") or "TBA"
                    lines.append(
                        f"- **{a.get('organization_name')} — {a.get('post_name')}** (Job #{a.get('job_id')})\n"
                        f"  - Date: **{ex_date}** {ex_time} | Roll: `{a.get('roll_number')}` | Center: {center}"
                    )
                return "\n".join(lines)
            return (
                "📅 **Upcoming Examinations**\n"
                "- **Bangladesh Bank — Assistant Director (ICT) (Job #328):** 11 Dec 2026, 04:00 PM – 05:00 PM at Lalbagh Govt. Model School & College (Roll `109733`).\n"
                "- **BSCS Senior Officer (Job #26101):** 13 Nov 2026, 03:00 PM – 04:00 PM at Shamsul Hoque Khan School & College (Roll `116683`)."
            )

        now = datetime.now(timezone.utc)
        return (
            f"👋 I'm CareerTrack BD Assistant. I can help you with:\n"
            f"- Exam schedules and admit cards\n"
            f"- Application status updates\n"
            f"- Seat plan lookup by roll number\n"
            f"- Exam preparation checklist\n\n"
            f"Try asking: *'What examinations do I have this month?'* or *'Generate exam preparation checklist'*\n\n"
            f"_(Current time: {now.strftime('%Y-%m-%d %H:%M UTC')})_"
        )

    async def _call_ollama_api(
        self,
        messages: list[dict],
        system_prompt: str,
    ) -> str | None:
        """Call Ollama /api/chat (supporting ngrok-skip-browser-warning & automatic model fallback)."""
        headers = {
            "Content-Type": "application/json",
            "ngrok-skip-browser-warning": "true",
        }
        model_name = self._clean_model_name()
        payload_msgs = [{"role": "system", "content": system_prompt}] + messages

        try:
            import httpx

            async with httpx.AsyncClient(timeout=25.0, headers=headers) as client:
                resp = await client.post(
                    f"{self.ollama_url}/api/chat",
                    json={"model": model_name, "messages": payload_msgs, "stream": False},
                )
                if resp.status_code == 404:
                    tags_resp = await client.get(f"{self.ollama_url}/api/tags")
                    if tags_resp.status_code == 200:
                        installed = [m.get("name") for m in tags_resp.json().get("models", []) if m.get("name")]
                        preferred = next(
                            (m for m in installed if "llama3" in m or "qwen3" in m or "openchat" in m),
                            installed[0] if installed else None,
                        )
                        if preferred:
                            model_name = preferred
                            resp = await client.post(
                                f"{self.ollama_url}/api/chat",
                                json={"model": model_name, "messages": payload_msgs, "stream": False},
                            )
                resp.raise_for_status()
                content = resp.json().get("message", {}).get("content", "").strip()
                if content:
                    self.last_model = model_name
                    return content
        except ImportError:
            # Stdlib fallback when httpx is not installed in local .venv
            try:
                import urllib.request

                def _post_sync() -> str | None:
                    req = urllib.request.Request(
                        f"{self.ollama_url}/api/chat",
                        data=json.dumps({"model": model_name, "messages": payload_msgs, "stream": False}).encode("utf-8"),
                        headers=headers,
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=25) as r:
                        data = json.loads(r.read().decode("utf-8"))
                        return data.get("message", {}).get("content", "").strip() or None

                content = await asyncio.to_thread(_post_sync)
                if content:
                    self.last_model = model_name
                    return content
            except Exception as exc:
                print(f"Ollama stdlib fallback notice: {exc}")
        except Exception as exc:
            print(f"Ollama fallback notice: {exc}")
        return None

    async def _call_openai_api(
        self,
        messages: list[dict],
        system_prompt: str,
        max_tokens: int,
    ) -> str:
        """Call OpenAI-compatible API when key is available."""
        try:
            import httpx

            payload = {
                "model": settings.LLM_MODEL,
                "messages": [{"role": "system", "content": system_prompt}] + messages,
                "max_tokens": max_tokens,
                "temperature": 0.7,
            }
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.post(
                    f"{settings.OPENAI_API_BASE}/chat/completions",
                    json=payload,
                    headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
                )
                resp.raise_for_status()
                data = resp.json()
                return data["choices"][0]["message"]["content"]
        except Exception as exc:
            return f"⚠️ LLM API error: {exc}. Using fallback mode."


# Singleton
llm_client = LLMClient()
