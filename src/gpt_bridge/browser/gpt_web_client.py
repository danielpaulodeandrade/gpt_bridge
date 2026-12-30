import asyncio
import json
import os
import shutil
import socket
import subprocess
import time
import urllib.request
import uuid
import re

from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlparse

from playwright.async_api import TimeoutError as PlaywrightTimeoutError
from playwright.async_api import async_playwright

from gpt_bridge.session_registry import register_chat

ROOT = Path(__file__).resolve().parents[3]
PROFILE_DIR = ROOT / ".browser_profile"
DOM_CAPTURE_DIR = ROOT / "data" / "captures" / "web_dom"

GPT_WEB_HOSTS = {"chatgpt.com", "www.chatgpt.com"}

EDITOR_SELECTOR = '[contenteditable="true"][data-composer-markdown]'
SEND_SELECTOR = '[data-composer-primary-action][aria-label="Enviar"]'
ACTION_SELECTOR = "[data-composer-primary-action]"
RESPONSE_SELECTOR = "[data-chatgpt-assistant-response]"
RESPONSE_BODY_SELECTOR = "[data-response-body]"
PROMPT_SELECTOR = "[data-accepted-prompt-id]"
MESSAGE_ID_SELECTOR = "[data-chatgpt-selection-message-id]"

CHROME_PATH = (
    Path(os.environ.get("PROGRAMFILES", r"C:\Program Files"))
    / "Google"
    / "Chrome"
    / "Application"
    / "chrome.exe"
)

CDP_HOST = "127.0.0.1"
CDP_START_TIMEOUT = 30

class GPTWebClient:
    def __init__(self, chat_url: str | None = None) -> None:
        self._pw = None
        self._browser = None
        self._context = None
        self._page = None
        self._chrome_process = None
        self._cdp_port = None
        self._lock = asyncio.Lock()
        self._chat_url = self._validate_chat_url(
            chat_url or "https://chatgpt.com/"
        )

    @staticmethod
    def _get_free_port() -> int:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind((CDP_HOST, 0))
            return sock.getsockname()[1]

    @staticmethod
    def _resolve_chrome_path() -> Path:
        candidates = [
            CHROME_PATH,
            Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"))
            / "Google" / "Chrome" / "Application" / "chrome.exe",
            Path(os.environ.get("LOCALAPPDATA", ""))
            / "Google" / "Chrome" / "Application" / "chrome.exe",
        ]

        for candidate in candidates:
            if candidate.is_file():
                return candidate

        discovered = shutil.which("chrome")
        if discovered:
            return Path(discovered)

        raise FileNotFoundError("Google Chrome não foi encontrado.")

    async def _wait_for_cdp(self) -> None:
        deadline = time.monotonic() + CDP_START_TIMEOUT
        endpoint = f"http://{CDP_HOST}:{self._cdp_port}/json/version"

        while time.monotonic() < deadline:
            if self._chrome_process.poll() is not None:
                raise RuntimeError(
                    "O processo do Chrome encerrou antes de disponibilizar o CDP."
                )

            try:
                await asyncio.to_thread(
                    lambda: urllib.request.urlopen(endpoint, timeout=1).read()
                )
                return
            except (URLError, OSError):
                await asyncio.sleep(0.25)

        raise TimeoutError("Chrome não disponibilizou o endpoint CDP.")

    async def start(self) -> None:
        try:
            chrome_path = self._resolve_chrome_path()
            self._cdp_port = self._get_free_port()

            self._chrome_process = subprocess.Popen(
                [
                    str(chrome_path),
                    f"--remote-debugging-address={CDP_HOST}",
                    f"--remote-debugging-port={self._cdp_port}",
                    f"--user-data-dir={PROFILE_DIR}",
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--start-maximized",
                    self._chat_url,
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
            )

            await self._wait_for_cdp()

            self._pw = await async_playwright().start()
            self._browser = await self._pw.chromium.connect_over_cdp(
                f"http://{CDP_HOST}:{self._cdp_port}"
            )

            if not self._browser.contexts:
                raise RuntimeError("Chrome conectado, mas nenhum contexto foi encontrado.")

            self._context = self._browser.contexts[0]

            await self._context.grant_permissions(
                ["clipboard-read", "clipboard-write"],
                origin="https://chatgpt.com",
            )

            pages = self._context.pages

            self._page = next(
                (
                    page
                    for page in pages
                    if urlparse(page.url).netloc.lower() in GPT_WEB_HOSTS
                ),
                None,
            )

            if self._page is None:
                self._page = pages[0] if pages else await self._context.new_page()
                await self._page.goto(
                    "https://chatgpt.com/",
                    wait_until="domcontentloaded",
                )

            await self._get_visible_editor()

            browser = await self.browser_status()
            register_chat(browser)

        except Exception:
            await self.stop()
            raise

    async def stop(self) -> None:
        if self._pw:
            try:
                await self._pw.stop()
            except Exception as error:
                print(
                    "[gpt-web-client] Erro ao desconectar Playwright: "
                    f"{type(error).__name__}: {error}"
                )
            finally:
                self._pw = None

        self._browser = None
        self._context = None
        self._page = None

        process = self._chrome_process
        self._chrome_process = None

        if process and process.poll() is None:
            try:
                if os.name == "nt":
                    result = await asyncio.create_subprocess_exec(
                        "taskkill",
                        "/PID",
                        str(process.pid),
                        "/T",
                        "/F",
                        stdout=asyncio.subprocess.DEVNULL,
                        stderr=asyncio.subprocess.DEVNULL,
                    )
                    await result.wait()
                else:
                    process.terminate()
                    await asyncio.to_thread(process.wait, 10)

            except Exception as error:
                print(
                    "[gpt-web-client] Erro ao encerrar Chrome: "
                    f"{type(error).__name__}: {error}"
                )

        self._cdp_port = None

    async def browser_status(self) -> dict:
        """Identifica a página e o contexto atual do GPT Web."""
        full_url = self._page.url if self._page else ""
        title = await self._page.title() if self._page else ""

        parsed = urlparse(full_url)
        host = (parsed.hostname or "").lower()
        parts = parsed.path.strip("/").split("/") if parsed.path.strip("/") else []

        is_gpt_web = host in GPT_WEB_HOSTS

        chat_type = "unrecognized"
        chat_id = None
        project_id = None
        project_slug = None

        if is_gpt_web:
            if not parts:
                chat_type = "new_chat"

            elif len(parts) == 2 and parts[0] == "c":
                chat_type = "chat"
                chat_id = parts[1]

            elif (
                len(parts) == 3
                and parts[0] == "g"
                and parts[1].startswith("g-p-")
                and parts[2] == "project"
            ):
                candidate = parts[1][4:]

                if re.fullmatch(r"[0-9a-fA-F]{32}", candidate):
                    chat_type = "project_context"
                    project_id = candidate

            elif (
                len(parts) == 4
                and parts[0] == "g"
                and parts[1].startswith("g-p-")
                and parts[2] == "c"
            ):
                project_match = re.fullmatch(
                    r"g-p-([0-9a-fA-F]{32})-(.+)",
                    parts[1],
                )

                if project_match:
                    project_id = project_match.group(1)
                    project_slug = project_match.group(2)
                    chat_id = parts[3]
                    chat_type = "project_chat"

        return {
            "started": bool(self._page and not self._page.is_closed()),
            "url": parsed.path.lstrip("/"),
            "full_url": full_url,
            "title": title,
            "is_gpt_web": is_gpt_web,
            "chat_type": chat_type,
            "chat_id": chat_id,
            "project_id": project_id,
            "project_slug": project_slug,
        }

    async def _capture_dom(
        self,
        diagnostic_id: str,
        phase: str,
    ) -> None:
        try:
            structure = await self._page.evaluate(
                """() => {
                    const describe = (element) => {
                        const attributes = {};

                        for (const attribute of element.attributes) {
                            if (
                                attribute.name.startsWith("data-") ||
                                attribute.name.startsWith("aria-") ||
                                ["id", "class", "role"].includes(attribute.name)
                            ) {
                                attributes[attribute.name] =
                                    attribute.value.slice(0, 300);
                            }
                        }

                        const rect = element.getBoundingClientRect();
                        const style = getComputedStyle(element);

                        return {
                            tag: element.tagName.toLowerCase(),
                            attributes,
                            visible: (
                                rect.width > 0 &&
                                rect.height > 0 &&
                                style.visibility !== "hidden" &&
                                style.display !== "none"
                            ),
                            disabled: Boolean(element.disabled),
                            text_length: (element.innerText || "").length
                        };
                    };

                    const editor = document.querySelector(
                        '[contenteditable="true"][data-composer-markdown]'
                    );

                    const send = document.querySelector(
                        '[data-composer-primary-action]'
                    );

                    const responses = Array.from(
                        document.querySelectorAll(
                            '[data-chatgpt-assistant-response]'
                        )
                    );

                    const prompts = Array.from(
                        document.querySelectorAll(
                            '[data-accepted-prompt-id]'
                        )
                    );

                    const messageIds = Array.from(
                        document.querySelectorAll(
                            '[data-chatgpt-selection-message-id]'
                        )
                    );

                    const contextStatus = document.querySelector(
                        'aside[role="status"]'
                    );

                    return {
                        url: location.href,
                        editor: editor ? describe(editor) : null,
                        send: send ? describe(send) : null,
                        accepted_prompts: prompts.slice(-5).map(describe),
                        message_ids: messageIds.slice(-10).map(describe),
                        response_count: responses.length,
                        responses: responses.slice(-5).map((response) => {
                            const body = response.querySelector(
                                '[data-response-body]'
                            );

                            return {
                                response: describe(response),
                                body: body ? describe(body) : null,
                                text_length: body
                                    ? (body.innerText || "").length
                                    : 0
                            };
                        }),
                        context_status: contextStatus
                            ? {
                                ...describe(contextStatus),
                                text: (contextStatus.innerText || "")
                                    .slice(0, 1000)
                            }
                            : null
                    };
                }"""
            )

            DOM_CAPTURE_DIR.mkdir(parents=True, exist_ok=True)

            path = DOM_CAPTURE_DIR / f"{diagnostic_id}_{phase}.json"

            path.write_text(
                json.dumps(
                    {
                        "diagnostic_id": diagnostic_id,
                        "phase": phase,
                        "structure": structure,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )

            print(f"[gpt-web-dom] Captura: {path}")

        except Exception as error:
            print(
                "[gpt-web-dom] Falha no diagnóstico: "
                f"{type(error).__name__}: {error}"
            )

    async def _response_snapshot(self) -> list[dict]:
        return await self._page.locator(RESPONSE_SELECTOR).evaluate_all(
            """elements => elements.map(element => {
                const body = element.querySelector(
                    '[data-response-body]'
                );

                const message = element.querySelector(
                    '[data-chatgpt-selection-message-id]'
                ) || element.closest(
                    '[data-chatgpt-selection-message-id]'
                );

                const unitKey = element.getAttribute(
                    'data-chatgpt-search-unit-key'
                ) || "";

                return {
                    prompt_id: unitKey.split(":")[0] || null,
                    message_id: body?.getAttribute("data-response-body") || null,
                    text: body?.innerText?.trim() || ""
                };
            })"""
        )

    async def _accepted_prompt_ids(self) -> set[str]:
        return set(
            await self._page.locator(PROMPT_SELECTOR).evaluate_all(
                """elements => elements.map(
                    element => element.getAttribute(
                        'data-accepted-prompt-id'
                    )
                ).filter(Boolean)"""
            )
        )

    async def ask(
        self,
        prompt: str,
        timeout_s: float = 120,
    ) -> str:
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("Prompt vazio.")

        if self._page is None or self._page.is_closed():
            raise RuntimeError("Página GPT Web indisponível.")

        async with self._lock:
            diagnostic_id = f"gpt_{uuid.uuid4().hex}"

            await self._capture_dom(diagnostic_id, "before")

            #before_responses = await self._response_snapshot()
            before_prompt_ids = await self._accepted_prompt_ids()
            """
            before_message_ids = {
                item["message_id"]
                for item in before_responses
                if item["message_id"]
            }
            """

            editor = await self._get_visible_editor()

            await editor.click()
            await editor.fill(prompt)

            initial_browser = await self.browser_status()
            initial_type = initial_browser.get("chat_type")
            initial_project_id = initial_browser.get("project_id")
            initial_chat_id = initial_browser.get("chat_id")

            send = self._page.locator(SEND_SELECTOR).first

            await send.wait_for(
                state="visible",
                timeout=15_000,
            )

            await send.click()

            loop = asyncio.get_running_loop()
            deadline = loop.time() + timeout_s

            await self._capture_dom(diagnostic_id, "submitted")

            target_message_id = None
            previous_text = None
            stable_count = 0
            accepted_prompt_seen = False
            target_prompt_id = None
            session_registered = False
            session_url_candidate = None
            session_url_stable_count = 0

            while loop.time() < deadline:
                await asyncio.sleep(1)

                current_prompt_ids = await self._accepted_prompt_ids()

                new_prompt_ids = current_prompt_ids - before_prompt_ids

                if len(new_prompt_ids) > 1:
                    await self._capture_dom(
                        diagnostic_id,
                        "ambiguous_responses",
                    )
                    raise RuntimeError(
                        "Mais de um novo prompt GPT foi identificado."
                    )

                if len(new_prompt_ids) == 1:
                    target_prompt_id = next(iter(new_prompt_ids))
                    accepted_prompt_seen = True

                if target_prompt_id is None:
                    continue

                if not session_registered:
                    browser = await self.browser_status()
                    current_type = browser.get("chat_type")

                    context_valid = False

                    if initial_type == "new_chat":
                        context_valid = current_type == "chat"

                    elif initial_type == "project_context":
                        context_valid = (
                            current_type == "project_chat"
                            and browser.get("project_id") == initial_project_id
                        )

                    elif initial_type == "chat":
                        context_valid = (
                            current_type == "chat"
                            and browser.get("chat_id") == initial_chat_id
                        )

                    elif initial_type == "project_chat":
                        context_valid = (
                            current_type == "project_chat"
                            and browser.get("chat_id") == initial_chat_id
                            and browser.get("project_id") == initial_project_id
                        )

                    current_url = browser.get("full_url")

                    if context_valid and current_url:
                        if current_url == session_url_candidate:
                            session_url_stable_count += 1
                        else:
                            session_url_candidate = current_url
                            session_url_stable_count = 1
                    else:
                        session_url_candidate = None
                        session_url_stable_count = 0

                    if session_url_stable_count >= 2:
                        register_chat(browser)
                        session_registered = True

                        print(
                            "[gpt-web-client] Sessão persistida após "
                            "aceitação do prompt: "
                            f"{current_url}"
                        )

                responses = await self._response_snapshot()

                new_responses = [
                    item
                    for item in responses
                    if item["prompt_id"] == target_prompt_id
                ]

                if not new_responses:
                    continue

                if len(new_responses) > 1:
                    await self._capture_dom(
                        diagnostic_id,
                        "ambiguous_responses",
                    )
                    raise RuntimeError(
                        "Mais de uma resposta GPT foi associada ao prompt enviado."
                    )

                response = new_responses[0]
                message_id = response["message_id"]
                text = response["text"]

                if not text:
                    previous_text = None
                    stable_count = 0
                    continue

                if target_message_id is None:
                    target_message_id = message_id

                elif message_id and message_id != target_message_id:
                    raise RuntimeError(
                        "A mensagem de resposta mudou durante a captura."
                    )

                if text == previous_text:
                    stable_count += 1
                else:
                    previous_text = text
                    stable_count = 1

                actions = self._page.locator(ACTION_SELECTOR)

                action_ready = False
                action_label = None

                for index in range(await actions.count()):
                    candidate = actions.nth(index)

                    if not await candidate.is_visible():
                        continue

                    if not await candidate.is_enabled():
                        continue

                    action_ready = True
                    action_label = await candidate.get_attribute("aria-label")
                    break

                generation_finished = (
                    action_ready
                    and action_label != "Parar"
                )

                if stable_count >= 3 and generation_finished:
                    await self._capture_dom(
                        diagnostic_id,
                        "accepted",
                    )

                    print(
                        "[gpt-web-client] Resposta aceita: "
                        f"message_id={target_message_id}; "
                        f"caracteres={len(text)}; "
                        f"prompt_accepted={accepted_prompt_seen}"
                    )

                    browser = await self.browser_status()
                    register_chat(browser)

                    return text

            await self._capture_dom(diagnostic_id, "timeout")

            raise TimeoutError(
                "Resposta GPT Web não obtida dentro do tempo limite."
            )

    @staticmethod
    def _validate_chat_url(chat_url: str) -> str:
        parsed = urlparse(chat_url)

        if (
            parsed.scheme != "https"
            or parsed.netloc.lower() not in GPT_WEB_HOSTS
            or not parsed.path.startswith(("/", "/c/", "/g/"))
        ):
            raise ValueError("URL de chat inválida. Use uma URL do ChatGPT.")

        return chat_url

    async def _get_visible_editor(self):
        """Localiza o editor visível do GPT Web."""
        editors = self._page.locator(EDITOR_SELECTOR)

        await editors.first.wait_for(
            state="attached",
            timeout=15_000,
        )

        for index in range(await editors.count()):
            editor = editors.nth(index)

            if await editor.is_visible():
                return editor

        raise RuntimeError(
            "Nenhum editor visível foi encontrado no GPT Web."
        )

