from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.exceptions import HTTPException, RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from auth import bootstrap_admin_key, hash_token
from config import (
    ATTACH_DIR,
    DB_PATH,
    DEFAULT_ORG_ID,
    LEGACY_ADMIN_DB,
    MAIL_DOMAIN,
    PUBLIC_BASE,
    SPECS_DIR,
)
from db import Store
from errors import error_body, http_error_handler
from mcp import router as mcp_router
from routers import (
    drafts,
    extensions,
    inboxes,
    internal,
    messages,
    owner,
    platform,
    shim_v1,
    threads,
    webhooks,
)
from timeutil import utc_now

app = FastAPI(
    title="AgentPost API (AgentMail-compatible wire)",
    version="0.2.0",
    description="AgentPost control plane; wire-compatible with AgentMail /v0. Base URL https://agentmail.llmworld.net",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_exception_handler(HTTPException, http_error_handler)
app.add_exception_handler(StarletteHTTPException, http_error_handler)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_request, exc: RequestValidationError):
    errors = []
    for e in exc.errors():
        loc = ".".join(str(x) for x in e.get("loc", ()) if x != "body")
        errors.append(
            {
                "path": loc or "body",
                "code": e.get("type") or "validation_error",
                "message": e.get("msg") or "invalid",
            }
        )
    return JSONResponse(
        status_code=422,
        content=error_body(
            "validation_error",
            "request validation failed",
            code="validation_error",
            extra={"errors": errors},
        ),
    )


app.include_router(platform.router)
app.include_router(inboxes.router)
app.include_router(messages.router)
app.include_router(threads.router)
app.include_router(drafts.router)
app.include_router(webhooks.router)
app.include_router(extensions.router)
app.include_router(owner.router)
app.include_router(internal.router)
app.include_router(shim_v1.router)
app.include_router(mcp_router.router)


@app.on_event("startup")
def startup() -> None:
    ATTACH_DIR.mkdir(parents=True, exist_ok=True)
    store = Store(DB_PATH)
    store.ensure_bootstrap(DEFAULT_ORG_ID, MAIL_DOMAIN)
    # Platform org uses the same single-tier account limits as everyone else.
    try:
        from services.plans import DEFAULT_PLAN

        store.apply_plan(DEFAULT_ORG_ID, DEFAULT_PLAN)
    except Exception as e:
        print(f"[mail-api] bootstrap plan apply skipped: {e}")
    if LEGACY_ADMIN_DB.exists():
        try:
            from migrate_legacy_admin import migrate

            result = migrate(LEGACY_ADMIN_DB, store)
            print(f"[mail-api] legacy admin.db migrate: {result}")
        except Exception as e:
            print(f"[mail-api] legacy admin.db migrate skipped: {e}")
    bootstrap = bootstrap_admin_key(store, DEFAULT_ORG_ID)
    app.state.store = store
    app.state.public_base = PUBLIC_BASE
    app.state.bootstrap_api_key = bootstrap
    if bootstrap:
        key_path = DB_PATH.parent / ".bootstrap_api_key"
        key_path.write_text(bootstrap + "\n")
        print(f"[mail-api] bootstrap API key written to {key_path}")
    from services.inbound_sync import start_inbound_sync
    from services.retention import start_retention_cleanup
    from services.smtp_policy import start_smtp_policy

    from services.at_rest import enabled as at_rest_enabled

    print(f"[mail-api] at-rest encryption: {'on' if at_rest_enabled() else 'off'}")
    start_inbound_sync(store)
    start_retention_cleanup(store)
    start_smtp_policy()


@app.get("/")
async def root():
    return {
        "name": "llmworld mail-api",
        "compat": "agentmail-wire",
        "api": "/v0",
        "openapi": "/specs/openapi.json",
        "agent_openapi": "/specs/agent-openapi.json",
        "mcp": "/mcp",
        "asyncapi": "/specs/asyncapi.json",
        "docs": "/docs",
        "extensions": "/v0/extensions/llmworld",
        "agent_capabilities": "/v0/extensions/llmworld/agent/capabilities",
        "v1_shim": "/v1 (deprecated)",
    }


@app.get("/health")
async def health():
    return {"ok": True, "mailu": "up", "compat": "agentmail-v0", "v1_shim": True}


@app.get("/specs/openapi.json")
async def openapi_spec():
    path = SPECS_DIR / "openapi.json"
    if path.exists():
        return FileResponse(path, media_type="application/json")
    return JSONResponse({"error": "spec missing"}, status_code=404)


@app.get("/specs/agent-openapi.json")
async def agent_openapi_spec():
    """llmworld Agent subset (includes provision + extensions). Prefer over upstream snapshot."""
    path = SPECS_DIR / "agent-openapi.json"
    if path.exists():
        return FileResponse(path, media_type="application/json")
    return JSONResponse({"error": "agent spec missing"}, status_code=404)


@app.get("/specs/asyncapi.json")
async def asyncapi_spec():
    path = SPECS_DIR / "asyncapi.json"
    if path.exists():
        return FileResponse(path, media_type="application/json")
    return JSONResponse({"error": "spec missing"}, status_code=404)


@app.get("/compat/status")
async def compat_status():
    implemented = [
        "auth.me",
        "organizations",
        "agent.sign-up",
        "api-keys",
        "inboxes",
        "messages",
        "threads",
        "drafts",
        "webhooks",
        "polling-webhooks",
        "lists",
        "forwarding.stub",
        "pods",
        "domains.stub",
        "metrics",
        "calendar.stub",
        "files.stub",
        "apps.stub",
        "accounts.stub",
        "websockets",
        "extensions.llmworld",
        "extensions.llmworld.agent",
        "mcp",
        "inbound_sync",
        "delivery_events",
        "v1.shim",
    ]
    return {
        "compat": "agentmail-wire",
        "phase": "full-runtime",
        "implemented": implemented,
        "imap_smtp": {
            "imap": {"host": "mail.llmworld.net", "port": 993, "tls": True},
            "smtp": {"host": "mail.llmworld.net", "ports": [465, 587]},
            "username": "inbox email",
            "password": "API key",
            "folders": ["INBOX", "Sent", "Trash", "Spam"],
            "drafts": "use API",
            "auth": "Mailu front→admin checks password, then llmworld API keys via /internal/auth/imap",
            "permissions_note": (
                "IMAP allows unrestricted keys, or restricted keys that include "
                "inbox_read/message_read/message_update/message_send and label_*_read "
                "(AgentMail imap-smtp). Set IMAP_REQUIRE_UNRESTRICTED_KEY=1 to tighten."
            ),
            "folder_notes": {
                "Spam": "AgentMail name; Dovecot special_use=\\Junk (Mailu default Junk disabled via overrides)",
                "Sent": (
                    "SMTP submissions are BCC'd to localpart+sent@ and Sieve fileinto Sent; "
                    "inbound_sync projects Sent → outbound messages (quota + console). "
                    "SMTP over quota is rejected via /internal/smtp/check (Postfix policy + AUTH)."
                ),
            },
        },
    }


# 1x1 GIF
_PIXEL = (
    b"GIF89a\x01\x00\x01\x00\x80\x00\x00\xff\xff\xff\x00\x00\x00!\xf9\x04\x01"
    b"\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"
)


@app.get("/t/{message_id}.gif")
async def track_open(message_id: str):
    mid = message_id
    if mid.endswith(".gif"):
        mid = mid[:-4]
    store: Store = app.state.store
    with store.conn() as c:
        row = c.execute("SELECT * FROM messages WHERE message_id=?", (mid,)).fetchone()
        if row and not row["opened_at"]:
            labels = json.loads(row["labels_json"] or "[]")
            if "opened" not in labels:
                labels.append("opened")
            c.execute(
                "UPDATE messages SET labels_json=?, opened_at=?, updated_at=? WHERE message_id=?",
                (json.dumps(labels), utc_now(), utc_now(), mid),
            )
            inbox = c.execute(
                "SELECT * FROM inboxes WHERE inbox_id=? COLLATE NOCASE", (row["inbox_id"],)
            ).fetchone()
            row = c.execute("SELECT * FROM messages WHERE message_id=?", (mid,)).fetchone()
            if inbox:
                from serializers import message_out
                from services.events import enqueue_and_deliver

                payload = message_out(row)
                payload["delivery"] = {"event": "opened", "status": "opened"}
                enqueue_and_deliver(
                    store,
                    user_id=inbox["user_id"],
                    event_type="message.opened",
                    payload=payload,
                    inbox_id=inbox["inbox_id"],
                    workspace_id=inbox["workspace_id"],
                )
    return Response(content=_PIXEL, media_type="image/gif")


class ConnectionManager:
    def __init__(self):
        self.active: list[WebSocket] = []

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.active.append(ws)

    def disconnect(self, ws: WebSocket):
        if ws in self.active:
            self.active.remove(ws)

    async def broadcast(self, message: dict):
        dead = []
        for ws in self.active:
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)


manager = ConnectionManager()


@app.websocket("/v0")
@app.websocket("/v0/ws")
async def websocket_endpoint(websocket: WebSocket):
    api_key = websocket.query_params.get("api_key") or websocket.query_params.get("token")
    await manager.connect(websocket)
    try:
        if api_key:
            row = app.state.store.get_key_by_hash(hash_token(api_key))
            if not row:
                await websocket.send_json({"type": "error", "message": "unauthorized"})
                await websocket.close(code=4401)
                return
            await websocket.send_json(
                {
                    "type": "connected",
                    "user_id": row["user_id"],
                    "inbox_id": row.get("inbox_id"),
                }
            )
        else:
            await websocket.send_json({"type": "connected", "auth": "pending"})
        while True:
            data = await websocket.receive_text()
            try:
                msg = json.loads(data)
            except json.JSONDecodeError:
                msg = {"type": "ping"}
            if msg.get("type") == "auth" and msg.get("api_key"):
                row = app.state.store.get_key_by_hash(hash_token(msg["api_key"]))
                if not row:
                    await websocket.send_json({"type": "error", "message": "unauthorized"})
                else:
                    await websocket.send_json(
                        {"type": "authenticated", "user_id": row["user_id"]}
                    )
            elif msg.get("type") in ("ping", "subscribe"):
                await websocket.send_json(
                    {"type": "pong", "subscribed": msg.get("event_types") or ["*"]}
                )
            else:
                await websocket.send_json({"type": "ack"})
    except WebSocketDisconnect:
        manager.disconnect(websocket)


def create_app() -> FastAPI:
    return app


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8091, reload=False)
