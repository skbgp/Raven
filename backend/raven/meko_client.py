"""Meko MCP client for Raven.

Speaks Meko's Streamable HTTP MCP endpoint: JSON-RPC 2.0 over POST, JSON responses
(stateless). The same client works against:

- open-source Meko on this machine  (http://127.0.0.1:7777/mcp + client token)
- Meko Cloud                        (https://mcp.mekodata.ai/mcp + `mko_tkn_…` API key)

Tools are the same on both; the one deliberate difference handled here is knowledge-base
upload: local Meko can read a file path itself (`knowledgebase_upload_file`), Cloud takes a
presigned multipart upload (`knowledgebase_upload_document` → POST → status poll).
"""
from __future__ import annotations

import base64
import hashlib
import json
import mimetypes
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from .config import is_local_endpoint

BOOTSTRAP_CONV = "00000000-0000-0000-0000-000000000000"


class MekoError(RuntimeError):
    """Transport or protocol failure talking to Meko."""


class MekoToolError(MekoError):
    """A Meko tool answered with an in-band error."""

    def __init__(self, tool: str, code: str, detail: str, raw: Any = None):
        super().__init__(f"{tool}: {code}: {detail}")
        self.tool = tool
        self.code = code
        self.detail = detail
        self.raw = raw


@dataclass
class Hit:
    """One normalized search result from memory, knowledge base or past conversations."""

    source: str  # "memory" | "knowledge" | "conversation"
    id: str
    text: str
    score: float
    metadata: dict = field(default_factory=dict)
    agent: str | None = None
    datapack: str = "signals"
    raw: dict = field(default_factory=dict)


@dataclass
class SearchResult:
    query: str
    hits: list[Hit] = field(default_factory=list)
    tokens_saved: int = 0
    tokens_sent: int = 0
    baseline_tokens: int = 0
    raw: dict = field(default_factory=dict)

    def by_source(self, source: str) -> list[Hit]:
        return [h for h in self.hits if h.source == source]


def _as_float(v: Any, default: float = 0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _kb_score(item: dict) -> float:
    """0..1 relevance for a knowledge-base chunk.

    Local Meko gives a cross-encoder rerank_score plus a hybrid `rank`; Cloud gives
    rerank_score on hosted deployments too. Fall back to rank then to 1-distance.
    """
    if item.get("rerank_score") is not None:
        return _as_float(item.get("rerank_score"))
    if item.get("rank") is not None:
        return _as_float(item.get("rank"))
    if item.get("distance") is not None:
        return max(0.0, 1.0 - _as_float(item.get("distance")))
    return _as_float(item.get("score"))


def _conv_hit_text(item: dict) -> str:
    for key in ("text", "content", "chunk_text", "message", "message_text", "input", "output"):
        if isinstance(item.get(key), str) and item[key].strip():
            return item[key]
    return json.dumps(item, ensure_ascii=False)[:400]


def normalize_context_search(reply: Any, query: str, datapack: str = "signals") -> SearchResult:
    """Turn a raw `context_search` reply (local or Cloud shape) into a SearchResult."""
    res = SearchResult(query=query, raw=reply if isinstance(reply, dict) else {})
    if not isinstance(reply, dict):
        return res
    results = reply.get("results") or {}
    if not isinstance(results, dict):
        return res

    for item in results.get("memory") or []:
        if not isinstance(item, dict):
            continue
        text = item.get("memory") or item.get("text") or ""
        res.hits.append(
            Hit(
                source="memory",
                id=str(item.get("id") or ""),
                text=text,
                score=_as_float(item.get("score")),
                metadata=item.get("metadata") or {},
                agent=item.get("agent_id"),
                datapack=datapack,
                raw=item,
            )
        )

    for item in results.get("knowledge_base") or []:
        if not isinstance(item, dict):
            continue
        res.hits.append(
            Hit(
                source="knowledge",
                id=str(item.get("id") or ""),
                text=item.get("chunk_text") or item.get("text") or "",
                score=_kb_score(item),
                metadata=item.get("metadata_filters") or {},
                agent=None,
                datapack=datapack,
                raw=item,
            )
        )

    conversation = results.get("conversation")
    conv_items: list[Any] = []
    if isinstance(conversation, dict):
        conv_items = list(conversation.get("hits") or [])
    elif isinstance(conversation, list):
        conv_items = conversation
    for item in conv_items:
        if not isinstance(item, dict):
            continue
        score = _as_float(item.get("score", item.get("similarity", item.get("rank", 0.0))))
        res.hits.append(
            Hit(
                source="conversation",
                id=str(item.get("id") or item.get("message_id") or ""),
                text=_conv_hit_text(item),
                score=score,
                metadata={"conversation_id": item.get("conversation_id")},
                agent=item.get("agent_id"),
                datapack=datapack,
                raw=item,
            )
        )

    ts = reply.get("token_savings") or {}
    if isinstance(ts, dict):
        # Some reply shapes carry totals at the top level, others only per source.
        saved = ts.get("tokens_saved")
        sent = ts.get("tokens_sent")
        baseline = ts.get("total_tokens")
        sub_saved = sub_sent = 0
        for key in ("memory", "knowledge_base", "conversation"):
            sub = ts.get(key)
            if isinstance(sub, dict):
                sub_saved += int(_as_float(sub.get("tokens_saved")))
                sub_sent += int(_as_float(sub.get("tokens_sent")))
        if saved is None:
            saved = sub_saved
        if sent is None:
            sent = sub_sent
        if baseline is None:
            baseline = ts.get("baseline_tokens", 0)
        res.tokens_saved = int(_as_float(saved))
        res.tokens_sent = int(_as_float(sent))
        res.baseline_tokens = int(_as_float(baseline))
    return res


def normalize_kb_search(reply: Any, query: str, datapack: str = "intel") -> SearchResult:
    """Turn a `knowledgebase_search` reply into a SearchResult of knowledge Hits.

    Used for the intel datapack because Meko Cloud's `context_search` does not return
    promoted-memory chunks, while `knowledgebase_search` returns both documents and
    promoted memories on Cloud and local Meko alike.
    """
    res = SearchResult(query=query, raw=reply if isinstance(reply, dict) else {})
    if not isinstance(reply, dict):
        return res
    for item in reply.get("results") or []:
        if not isinstance(item, dict):
            continue
        res.hits.append(
            Hit(
                source="knowledge",
                id=str(item.get("id") or ""),
                text=item.get("chunk_text") or item.get("text") or "",
                score=_kb_score(item),
                metadata=item.get("metadata_filters") or {},
                agent=None,
                datapack=datapack,
                raw=item,
            )
        )
    n = len(res.hits)
    res.tokens_sent = 1000 * n
    ts = reply.get("token_savings") or {}
    if isinstance(ts, dict):
        res.tokens_saved = int(_as_float(ts.get("tokens_saved")))
        res.baseline_tokens = int(_as_float(ts.get("total_tokens")))
    return res


def normalize_memory_search(reply: Any, query: str, datapack: str = "signals") -> SearchResult:
    """Turn a raw `memory_search` reply into a SearchResult of memory Hits."""
    res = SearchResult(query=query, raw=reply if isinstance(reply, dict) else {})
    if not isinstance(reply, dict):
        return res
    for item in reply.get("results") or []:
        if not isinstance(item, dict):
            continue
        meta = item.get("metadata")
        if isinstance(meta, str):
            try:
                meta = json.loads(meta)
            except (json.JSONDecodeError, TypeError):
                meta = {}
        if not isinstance(meta, dict):
            meta = {}
        res.hits.append(
            Hit(
                source="memory",
                id=str(item.get("id") or ""),
                text=item.get("memory") or item.get("text") or "",
                score=_as_float(item.get("score")),
                metadata=meta,
                agent=item.get("agent_id"),
                datapack=datapack,
                raw=item,
            )
        )
    return res


class MekoClient:
    """Synchronous MCP client for one Meko endpoint (safe to share across threads)."""

    def __init__(
        self,
        url: str,
        token: str,
        timeout: float = 30.0,
        user_agent: str = "raven-console/0.1 (meko-mcp-installer/1.0)",
    ):
        self.url = url.rstrip("/")
        self.token = (token or "").strip()
        self.timeout = timeout
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "User-Agent": user_agent,
        }
        if self.token:
            if not self.is_local and not self.url.startswith("https://"):
                raise ValueError("Use HTTPS when sending a key to a remote Meko endpoint.")
            headers["Authorization"] = f"Bearer {self.token}"
        self._client = httpx.Client(headers=headers, timeout=timeout, follow_redirects=True)
        self._id = 0
        self._lock = threading.Lock()
        self._init_lock = threading.Lock()
        self._initialized = False
        self._bootstrap_conv: str | None = None
        self.calls = 0

    # ------------------------------------------------------------------ transport
    @property
    def is_local(self) -> bool:
        return is_local_endpoint(self.url)

    def close(self) -> None:
        try:
            self._client.close()
        except Exception:
            pass

    def _next_id(self) -> int:
        with self._lock:
            self._id += 1
            return self._id

    def _post(self, payload: dict) -> dict:
        last_err: Exception | None = None
        for attempt in range(3):
            try:
                r = self._client.post(self.url, json=payload)
                if r.status_code in (429, 502, 503) and attempt < 2:
                    time.sleep(0.4 * (attempt + 1))
                    continue
                if r.status_code >= 400:
                    body = r.text[:300]
                    raise MekoError(f"HTTP {r.status_code} from {self.url}: {body}")
                ctype = r.headers.get("content-type", "")
                if ctype.startswith("text/event-stream"):
                    return self._parse_sse(r.text)
                return r.json()
            except (httpx.TransportError, httpx.TimeoutException) as e:  # network hiccups
                last_err = e
                if attempt < 2:
                    time.sleep(0.3 * (attempt + 1))
                    continue
                raise MekoError(f"cannot reach Meko at {self.url}: {e}") from e
        raise MekoError(f"cannot reach Meko at {self.url}: {last_err}")

    @staticmethod
    def _parse_sse(text: str) -> dict:
        data_lines = [ln[5:].strip() for ln in text.splitlines() if ln.startswith("data:")]
        for chunk in reversed(data_lines):
            if chunk and chunk != "[DONE]":
                try:
                    return json.loads(chunk)
                except json.JSONDecodeError:
                    continue
        raise MekoError("empty SSE reply from Meko")

    def _rpc(self, method: str, params: dict | None = None) -> Any:
        self.calls += 1
        payload = {
            "jsonrpc": "2.0",
            "id": self._next_id(),
            "method": method,
            "params": params or {},
        }
        reply = self._post(payload)
        if isinstance(reply, dict) and reply.get("error") and "result" not in reply:
            err = reply["error"]
            raise MekoError(f"MCP error on {method}: {err}")
        return reply.get("result")

    def initialize(self, force: bool = False) -> None:
        if self._initialized and not force:
            return
        with self._init_lock:
            if self._initialized and not force:
                return
            self._rpc(
                "initialize",
                {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "raven-console", "version": "0.1.0"},
                },
            )
            try:  # notifications/initialized is optional on stateless servers; ignore failure
                self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
            except Exception:
                pass
            self._initialized = True

    # ------------------------------------------------------------------ tools
    def call(self, tool: str, arguments: dict | None = None, *, allow_error: bool = False) -> Any:
        self.initialize()
        arguments = {k: v for k, v in (arguments or {}).items() if v is not None}
        result = self._rpc("tools/call", {"name": tool, "arguments": arguments})
        if not isinstance(result, dict):
            raise MekoError(f"unexpected reply shape for {tool}: {result!r}")
        content = result.get("content") or []
        text = ""
        if content and isinstance(content, list):
            first = content[0]
            if isinstance(first, dict):
                text = first.get("text") or ""
        parsed: Any = None
        try:
            parsed = json.loads(text) if text else None
        except json.JSONDecodeError:
            parsed = None
        if result.get("isError"):
            detail = text[:500]
            if isinstance(parsed, dict):
                code = str(parsed.get("error") or "tool_error")
                detail = str(parsed.get("detail") or detail)
                if not allow_error:
                    raise MekoToolError(tool, code, detail, parsed)
                return parsed
            if not allow_error:
                raise MekoToolError(tool, "tool_error", detail, text)
            return {"error": "tool_error", "detail": detail}
        if parsed is None:
            if text:
                return {"_text": text}
            return result.get("structuredContent") or {}
        if isinstance(parsed, dict) and "error" in parsed and not allow_error:
            code = str(parsed.get("error"))
            detail = str(parsed.get("detail") or "")
            raise MekoToolError(tool, code, detail, parsed)
        return parsed

    def tools(self) -> list[str]:
        self.initialize()
        result = self._rpc("tools/list", {}) or {}
        return [t.get("name", "") for t in result.get("tools", [])]

    # ------------------------------------------------------------------ datapacks
    def _conv_bootstrap(self) -> str:
        return self._bootstrap_conv or BOOTSTRAP_CONV

    def _ensure_bootstrap_conv(self) -> str:
        """A real conversation id for datapack-level tools that demand one."""
        if self._bootstrap_conv:
            return self._bootstrap_conv
        created = self.call(
            "conversation_create",
            {
                "agent_id": "raven-bootstrap",
                "title": "raven bootstrap",
                "session_id": "raven-bootstrap",
                "metadata": {"source": "raven"},
            },
            allow_error=True,
        )
        cid = None
        if isinstance(created, dict):
            cid = created.get("id") or created.get("conversation_id")
        self._bootstrap_conv = cid or BOOTSTRAP_CONV
        return self._bootstrap_conv

    def list_datapacks(self) -> list[dict]:
        cid = self._conv_bootstrap()
        try:
            reply = self.call("datapack_list", {"conversation_id": cid})
        except MekoToolError as e:
            if e.code == "conversation_id_required":
                cid = self._ensure_bootstrap_conv()
                reply = self.call("datapack_list", {"conversation_id": cid})
            else:
                raise
        if isinstance(reply, list):
            return reply
        if isinstance(reply, dict):
            return reply.get("datapacks") or reply.get("result") or []
        return []

    def create_datapack(self, name: str, description: str = "") -> str:
        cid = self._ensure_bootstrap_conv()
        args: dict[str, Any] = {"name": name, "description": description, "conversation_id": cid}
        try:
            reply = self.call("datapack_create", args)
        except MekoToolError as e:
            # Cloud's datapack_create takes name/conversation_id/folder_id only; drop description.
            if "description" in (e.detail or "").lower() or "description" in (e.code or "").lower() or "unknown" in (e.detail or "").lower():
                reply = self.call("datapack_create", {"name": name, "conversation_id": cid})
            else:
                raise
        dp_id = reply.get("datapack_id") or reply.get("id") if isinstance(reply, dict) else None
        if not dp_id:
            raise MekoError(f"datapack_create returned no id: {reply!r}")
        return str(dp_id)

    def delete_datapack(self, datapack_id: str) -> None:
        cid = self._ensure_bootstrap_conv()
        self.call("datapack_delete", {"datapack_id": datapack_id, "conversation_id": cid}, allow_error=True)

    def describe_datapack(self, datapack_id: str, conversation_id: str | None = None) -> dict:
        return self.call(
            "datapack_describe",
            {"datapack_id": datapack_id, "conversation_id": conversation_id or self._conv_bootstrap()},
            allow_error=True,
        )

    def datapack_metrics(self, datapack_id: str, conversation_id: str | None = None) -> dict | None:
        try:
            return self.call(
                "datapack_metrics",
                {"datapack_id": datapack_id, "conversation_id": conversation_id or self._conv_bootstrap()},
            )
        except MekoToolError as e:
            if e.code in ("unknown_tool", "NOT_FOUND", "method_not_found"):
                return None
            raise
        except MekoError as e:
            # Meko Cloud has no datapack_metrics tool; the JSON-RPC call itself errors.
            if "unknown tool" in str(e).lower() or "mcp error" in str(e).lower():
                return None
            raise

    # ------------------------------------------------------------------ search
    def context_search(
        self,
        *,
        datapack_id: str,
        conversation_id: str,
        agent_id: str,
        query: str,
        limit: int = 6,
        force_source: str | None = None,
        tag: str = "signals",
        allow_error: bool = False,
        filters: dict | None = None,
    ) -> SearchResult:
        args: dict[str, Any] = {
            "query": query,
            "conversation_id": conversation_id,
            "agent_id": agent_id,
            "datapack_id": datapack_id,
            "limit": limit,
        }
        if force_source:
            args["force_source"] = force_source
        if filters:
            args["filters"] = filters
        try:
            reply = self.call("context_search", args, allow_error=allow_error)
        except MekoToolError:
            raise
        if not isinstance(reply, dict) or ("results" not in reply and "error" in reply):
            return SearchResult(query=query, raw=reply if isinstance(reply, dict) else {})
        return normalize_context_search(reply, query, datapack=tag)

    def intel_search(
        self,
        *,
        datapack_id: str,
        conversation_id: str,
        agent_id: str,
        query: str,
        limit: int = 4,
        allow_error: bool = True,
    ) -> SearchResult:
        """Search the intel datapack compatibly across engines.

        Local Meko's context_search already returns promoted-memory chunks; Meko Cloud's
        context_search drops them, while knowledgebase_search returns documents *and*
        promoted memories on both engines.
        """
        if self.is_local:
            return self.context_search(
                datapack_id=datapack_id,
                conversation_id=conversation_id,
                agent_id=agent_id,
                query=query,
                limit=limit,
                tag="intel",
                allow_error=allow_error,
            )
        raw = self.knowledgebase_search(
            datapack_id=datapack_id,
            conversation_id=conversation_id,
            agent_id=agent_id,
            query=query,
            limit=limit,
            allow_error=allow_error,
        )
        if isinstance(raw, dict) and raw.get("error"):
            return SearchResult(query=query, raw=raw)
        return normalize_kb_search(raw, query, datapack="intel")

    def memory_search(
        self,
        *,
        datapack_id: str,
        conversation_id: str,
        agent_id: str,
        query: str,
        limit: int = 8,
        allow_error: bool = False,
    ) -> dict:
        return self.call(
            "memory_search",
            {
                "query": query,
                "conversation_id": conversation_id,
                "agent_id": agent_id,
                "datapack_id": datapack_id,
                "limit": limit,
            },
            allow_error=allow_error,
        )

    def knowledgebase_search(
        self,
        *,
        datapack_id: str,
        conversation_id: str,
        agent_id: str,
        query: str,
        limit: int = 4,
        allow_error: bool = False,
    ) -> dict:
        return self.call(
            "knowledgebase_search",
            {
                "query": query,
                "conversation_id": conversation_id,
                "agent_id": agent_id,
                "datapack_id": datapack_id,
                "limit": limit,
            },
            allow_error=allow_error,
        )

    # ------------------------------------------------------------------ memory
    def memory_add(
        self,
        *,
        datapack_id: str,
        conversation_id: str,
        agent_id: str,
        text: str,
        metadata: dict | None = None,
    ) -> str | None:
        args: dict[str, Any] = {
            "text": text,
            "conversation_id": conversation_id,
            "agent_id": agent_id,
            "datapack_id": datapack_id,
        }
        if metadata:
            args["metadata"] = json.dumps(metadata)
        reply = self.call("memory_add", args)
        try:
            return reply["results"][0]["id"]
        except (KeyError, IndexError, TypeError):
            return None

    def memory_get_all(
        self,
        *,
        datapack_id: str,
        conversation_id: str,
        agent_id: str,
        promoted: bool = False,
        page: int = 1,
        page_size: int = 100,
    ) -> dict:
        return self.call(
            "memory_get_all",
            {
                "conversation_id": conversation_id,
                "agent_id": agent_id,
                "datapack_id": datapack_id,
                "promoted": promoted,
                "page": page,
                "page_size": page_size,
            },
            allow_error=True,
        )

    def memory_delete_all(
        self, *, datapack_id: str, conversation_id: str, agent_id: str
    ) -> dict:
        return self.call(
            "memory_delete_all",
            {"conversation_id": conversation_id, "agent_id": agent_id, "datapack_id": datapack_id},
            allow_error=True,
        )

    def memory_promote(
        self,
        *,
        datapack_id: str,
        conversation_id: str,
        agent_id: str,
        memory_ids: list[str],
    ) -> dict:
        return self.call(
            "memory_promote",
            {
                "memory_ids": memory_ids,
                "conversation_id": conversation_id,
                "agent_id": agent_id,
                "datapack_id": datapack_id,
            },
            allow_error=True,
        )

    # ------------------------------------------------------------------ conversations
    def conversation_create(
        self,
        *,
        datapack_id: str,
        agent_id: str,
        title: str,
        session_id: str | None = None,
        metadata: dict | None = None,
    ) -> str:
        args: dict[str, Any] = {
            "datapack_id": datapack_id,
            "agent_id": agent_id,
            "title": title[:120],
            "session_id": session_id or uuid.uuid4().hex,
        }
        if metadata:
            args["metadata"] = json.dumps(metadata)
        reply = self.call("conversation_create", args)
        cid = reply.get("id") or reply.get("conversation_id")
        if not cid:
            raise MekoError(f"conversation_create returned no id: {reply!r}")
        return str(cid)

    def conversation_add_message(
        self,
        *,
        datapack_id: str,
        conversation_id: str,
        agent_id: str,
        input_text: str,
        output_text: str,
        reasoning: str = "",
        plan: list[str] | None = None,
        metadata: dict | None = None,
    ) -> dict:
        args: dict[str, Any] = {
            "conversation_id": conversation_id,
            "agent_id": agent_id,
            "datapack_id": datapack_id,
            "input": input_text[:8000],
            "output": output_text[:8000],
        }
        if reasoning:
            args["reasoning"] = reasoning[:8000]
        if plan:
            args["plan"] = plan[:20]
        if metadata:
            args["metadata"] = json.dumps(metadata)
        return self.call("conversation_add_message", args, allow_error=True)

    def conversation_list(self, *, datapack_id: str, limit: int = 50) -> dict:
        return self.call(
            "conversation_list",
            {"datapack_id": datapack_id, "conversation_id": self._conv_bootstrap(), "limit": limit},
            allow_error=True,
        )

    # ------------------------------------------------------------------ knowledge base
    def knowledgebase_upload_file(
        self, *, datapack_id: str, conversation_id: str, path: str | Path, agent_id: str
    ) -> dict:
        path = Path(path)
        if self.is_local:
            return self.call(
                "knowledgebase_upload_file",
                {
                    "path": str(path.resolve()),
                    "conversation_id": conversation_id,
                    "datapack_id": datapack_id,
                    "agent_id": agent_id,
                },
                allow_error=True,
            )
        return self._cloud_upload(datapack_id, conversation_id, path, agent_id)

    def _cloud_upload(self, datapack_id: str, conversation_id: str, path: Path, agent_id: str) -> dict:
        data = path.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        head = base64.b64encode(data[:3072]).decode()
        reply = self.call(
            "knowledgebase_upload_document",
            {
                "filename": path.name,
                "size": len(data),
                "content_hash": sha,
                "content_head_base64": head,
                "conversation_id": conversation_id,
                "datapack_id": datapack_id,
            },
            allow_error=True,
        )
        if not isinstance(reply, dict) or reply.get("already_uploaded") or reply.get("error"):
            return reply
        url = reply.get("url")
        fields = reply.get("fields") or {}
        key = reply.get("key")
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        with httpx.Client(timeout=180) as hc:
            r = hc.post(
                url,
                data=fields,
                files={"file": (path.name, data, ctype)},
            )
            if r.status_code >= 400:
                return {"error": "upload_failed", "detail": f"HTTP {r.status_code}: {r.text[:200]}"}
        deadline = time.time() + 180
        status: dict = {}
        while time.time() < deadline:
            status = self.call(
                "knowledgebase_document_status",
                {"document_key": key, "conversation_id": conversation_id, "datapack_id": datapack_id},
                allow_error=True,
            )
            state = (status or {}).get("state")
            if state in ("completed", "failed"):
                return status
            time.sleep(1.0)
        return status

    # ------------------------------------------------------------------ artifacts
    def artifact_put(
        self,
        *,
        datapack_id: str,
        conversation_id: str,
        agent_id: str,
        filename: str,
        content: bytes,
        content_type: str = "application/octet-stream",
    ) -> dict:
        return self.call(
            "artifact_put",
            {
                "filename": filename,
                "content_base64": base64.b64encode(content).decode(),
                "content_type": content_type,
                "conversation_id": conversation_id,
                "datapack_id": datapack_id,
                "agent_id": agent_id,
            },
        )

    def artifact_get(
        self,
        *,
        datapack_id: str,
        conversation_id: str,
        agent_id: str,
        content_hash: str,
    ) -> dict:
        return self.call(
            "artifact_get",
            {
                "content_hash": content_hash,
                "conversation_id": conversation_id,
                "datapack_id": datapack_id,
                "agent_id": agent_id,
            },
            allow_error=True,
        )
