
from pathlib import Path

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

ROOT = Path(__file__).resolve().parents[1]
PROFILE_DIR = ROOT / ".browser_profile"

PROMPT = "Responda somente: bridge conectada."

EDITOR_SELECTOR = '[contenteditable="true"][data-composer-markdown]'
SEND_SELECTOR = '[data-composer-primary-action][aria-label="Enviar"]'
PROMPT_SELECTOR = "[data-accepted-prompt-id]"
RESPONSE_SELECTOR = "[data-chatgpt-assistant-response]"

with sync_playwright() as p:
    context = p.chromium.launch_persistent_context(
        user_data_dir=str(PROFILE_DIR),
        channel="chrome",
        headless=False,
        no_viewport=True,
        args=["--start-maximized"],
    )

    try:
        page = context.pages[0] if context.pages else context.new_page()
        page.goto("https://chatgpt.com/", wait_until="domcontentloaded")

        editor = page.locator(EDITOR_SELECTOR)
        editor.wait_for(state="visible", timeout=30_000)

        prompts_before = page.locator(PROMPT_SELECTOR).count()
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
                "selector": PROMPT_SELECTOR,
                "previousCount": prompts_before,
            },
            timeout=30_000,
        )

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

        print("Mensagem aceita pelo GPT Web.")
        print("Nova resposta detectada.")

        input(
            "Confirme a resposta no navegador. "
            "Pressione Enter para fechar..."
        )

    except PlaywrightTimeoutError:
        print(
            "\nErro: não foi possível confirmar o envio "
            "ou detectar o início da resposta."
        )
        input("Pressione Enter para fechar...")

    finally:
        context.close()
