import asyncio
import json
import uuid
from pathlib import Path
from urllib.parse import urlparse

from playwright.async_api import TimeoutError as PlaywrightTimeoutError
from playwright.async_api import async_playwright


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


class GPTWebClient:
    def __init__(self) -> None:
        self._pw = None
        self._context = None
        self._page = None
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        self._pw = await async_playwright().start()

        self._context = await self._pw.chromium.launch_persistent_context(
            user_data_dir=str(PROFILE_DIR),
            channel="chrome",
            headless=False,
            no_viewport=True,
            args=["--start-maximized"],
            ignore_default_args=["--disable-extensions"],
            permissions=["clipboard-read", "clipboard-write"],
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

        await self._page.locator(EDITOR_SELECTOR).first.wait_for(
            state="visible",
            timeout=60_000,
        )

    async def stop(self) -> None:
        if self._context:
            try:
                await self._context.close()
            except Exception as error:
                print(
                    "[gpt-web-client] Erro ao fechar contexto: "
                    f"{type(error).__name__}: {error}"
                )
            finally:
                self._context = None

        if self._pw:
            try:
                await self._pw.stop()
            except Exception as error:
                print(
                    "[gpt-web-client] Erro ao encerrar Playwright: "
                    f"{type(error).__name__}: {error}"
                )
            finally:
                self._pw = None

        self._page = None

    async def browser_status(self) -> dict:
        if self._page is None or self._page.is_closed():
            return {
                "started": False,
                "url": None,
                "full_url": None,
                "title": None,
                "is_gpt_web": False,
                "chat_type": "unavailable",
                "chat_id": None,
                "project_id": None,
            }

        full_url = self._page.url
        title = await self._page.title()

        parsed = urlparse(full_url)
        host = parsed.netloc.lower()
        parts = [part for part in parsed.path.split("/") if part]

        is_gpt_web = host in GPT_WEB_HOSTS
        chat_id = None
        project_id = None

        if not is_gpt_web:
            chat_type = "other_page"

        elif not parts:
            chat_type = "new_chat"

        elif len(parts) == 2 and parts[0] == "c":
            chat_id = parts[1]
            chat_type = "chat"

        elif len(parts) == 2 and parts[0] == "g" and parts[1].startswith("g-p-"):
            project_id = parts[1]
            chat_type = "project"

        elif (
            len(parts) == 4
            and parts[0] == "g"
            and parts[1].startswith("g-p-")
            and parts[2] == "c"
        ):
            project_id = parts[1]
            chat_id = parts[3]
            chat_type = "project_chat"

        else:
            chat_type = "unrecognized"

        return {
            "started": True,
            "url": parsed.path.lstrip("/"),
            "full_url": full_url,
            "title": title,
            "is_gpt_web": is_gpt_web,
            "chat_type": chat_type,
            "chat_id": chat_id,
            "project_id": project_id,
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
                    message_id: message
                        ? message.getAttribute(
                            'data-chatgpt-selection-message-id'
                        )
                        : null,
                    text: body ? (body.innerText || "").trim() : ""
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
            editor = self._page.locator(EDITOR_SELECTOR).first

            await editor.wait_for(
                state="visible",
                timeout=60_000,
            )

            await editor.click()
            await editor.fill(prompt)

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

                action = self._page.locator(ACTION_SELECTOR)

                action_ready = (
                    await action.count() == 1
                    and await action.is_visible()
                    and await action.is_enabled()
                )

                action_label = (
                    await action.get_attribute("aria-label")
                    if action_ready
                    else None
                )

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

                    return text

            await self._capture_dom(diagnostic_id, "timeout")

            raise TimeoutError(
                "Resposta GPT Web não obtida dentro do tempo limite."
            )