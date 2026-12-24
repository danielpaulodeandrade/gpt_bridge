
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

ROOT = Path(__file__).resolve().parents[1]
PROFILE_DIR = ROOT / ".browser_profile"

PROMPT = "Responda somente: resposta nova teste-001.1."

EDITOR_SELECTOR = '[contenteditable="true"][data-composer-markdown]'
SEND_SELECTOR = '[data-composer-primary-action][aria-label="Enviar"]'
RESPONSE_SELECTOR = "[data-chatgpt-assistant-response]"

with sync_playwright() as p:
    context = p.chromium.launch_persistent_context(
        user_data_dir=str(PROFILE_DIR),
        channel="chrome",
        headless=False,
        no_viewport=True,
        args=["--start-maximized"],
        permissions=["clipboard-read", "clipboard-write"],
    )

    try:
        page = context.pages[0] if context.pages else context.new_page()

        current_url = page.url
        current_host = urlparse(current_url).netloc.lower()

        if current_host not in {"www.chatgpt.com", "chatgpt.com"}:
            page.goto("https://chatgpt.com/", wait_until="domcontentloaded")
        else:
            print(f"Reutilizando conversa aberta: {current_url}")

        editor = page.locator(EDITOR_SELECTOR)
        editor.wait_for(state="visible", timeout=30_000)

        responses_before = page.locator(RESPONSE_SELECTOR).count()

        editor.click()
        editor.fill(PROMPT)

        send_button = page.locator(SEND_SELECTOR)
        send_button.wait_for(state="visible", timeout=10_000)
        send_button.click()

        page.wait_for_function(
            """({selector, previousCount}) =>
                document.querySelectorAll(selector).length > previousCount
            """,
            arg={
                "selector": RESPONSE_SELECTOR,
                "previousCount": responses_before,
            },
            timeout=90_000,
        )

        response = page.locator(RESPONSE_SELECTOR).last

        copy_button = response.get_by_role(
            "button",
            name="Copiar",
            exact=True,
        )

        copy_button.wait_for(state="visible", timeout=90_000)

        page.evaluate("navigator.clipboard.writeText('')")
        copy_button.click()

        copied = page.evaluate("navigator.clipboard.readText()").strip()

        if not copied:
            raise RuntimeError(
                "O botão foi clicado, mas o clipboard ficou vazio."
            )

        print("\n--- TEXTO COPIADO ---\n")
        print(copied)
        print("\n--- FIM ---\n")

        input("Confirme o texto exibido. Pressione Enter para fechar...")

    except PlaywrightTimeoutError:
        print(
            "\nErro: a resposta ou o botão 'Copiar' não apareceu "
            "dentro do tempo esperado."
            "\nConfira no Chrome se a resposta foi gerada e se "
            "o botão possui outro nome."
        )
        input("Pressione Enter para fechar...")

    finally:
        context.close()
