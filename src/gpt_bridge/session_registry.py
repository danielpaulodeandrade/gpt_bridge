
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


REGISTRY_FILE = Path("data/session/registry.json")

_registry: dict[str, Any] | None = None


def load_registry() -> dict[str, Any]:
    """Carrega o registro uma única vez e mantém o estado em memória."""
    global _registry

    if _registry is not None:
        return _registry

    default_registry = {
        "last_session_url": "https://chatgpt.com/",
        "chats": [],
    }

    if not REGISTRY_FILE.exists():
        _registry = default_registry
        return _registry

    try:
        with REGISTRY_FILE.open("r", encoding="utf-8") as file:
            registry = json.load(file)

        if not isinstance(registry, dict):
            registry = default_registry

        # Compatibilidade com registros antigos.
        if not registry.get("last_session_url"):
            registry["last_session_url"] = registry.get(
                "default_chat_url",
                "https://chatgpt.com/",
            )

        if not isinstance(registry.get("chats"), list):
            registry["chats"] = []

        registry.pop("default_chat_url", None)

        _registry = registry
        return _registry

    except (json.JSONDecodeError, OSError):
        _registry = default_registry
        return _registry


def save_registry(registry: dict[str, Any]) -> None:
    """Persiste o estado atual e mantém a referência em memória."""
    global _registry

    REGISTRY_FILE.parent.mkdir(parents=True, exist_ok=True)

    with REGISTRY_FILE.open("w", encoding="utf-8") as file:
        json.dump(registry, file, ensure_ascii=False, indent=2)

    _registry = registry


def register_chat(browser: dict[str, Any]) -> None:
    """Atualiza a última sessão e o histórico de conversas."""
    if not browser.get("is_gpt_web"):
        return

    chat_type = browser.get("chat_type")
    full_url = browser.get("full_url")

    if not full_url:
        return

    if chat_type not in ("new_chat", "chat", "project_chat"):
        return

    registry = load_registry()

    # Nova conversa sem projeto: ainda não existe chat_id.
    if chat_type == "new_chat":
        registry["last_session_url"] = full_url
        save_registry(registry)
        return

    chat_id = browser.get("chat_id")
    project_id = browser.get("project_id")

    if not chat_id:
        return

    if chat_type == "project_chat" and not project_id:
        return

    if chat_type == "chat" and project_id:
        return

    now = datetime.now(timezone.utc).isoformat()

    registry["last_session_url"] = full_url

    chats = registry["chats"]

    existing = next(
        (
            chat
            for chat in chats
            if chat.get("chat_id") == chat_id
            and chat.get("project_id") == project_id
        ),
        None,
    )

    if existing:
        existing["url"] = full_url
        existing["chat_type"] = chat_type
        existing["project_slug"] = browser.get("project_slug")
        existing["last_used_at"] = now
    else:
        chats.append({
            "url": full_url,
            "chat_id": chat_id,
            "project_id": project_id,
            "project_slug": browser.get("project_slug"),
            "chat_type": chat_type,
            "first_used_at": now,
            "last_used_at": now,
        })

    save_registry(registry)
