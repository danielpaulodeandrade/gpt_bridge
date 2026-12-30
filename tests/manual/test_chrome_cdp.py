from __future__ import annotations

import asyncio
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROFILE_DIR = PROJECT_ROOT / ".browser_profile"
CHROME_EXE = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
CHATGPT_URL = "https://chatgpt.com/"
EDITOR_SELECTOR = '[contenteditable="true"][data-composer-markdown]'
CDP_HOST = "127.0.0.1"
CDP_STARTUP_TIMEOUT = 30
CHATGPT_WAIT_TIMEOUT = 300
RELOAD_WAIT_TIMEOUT = 60


def log(message: str) -> None:
    timestamp = time.strftime("%H:%M:%S")
    print(f"[{timestamp}] {message}", flush=True)


def find_free_port() -> int:
    # The socket is released immediately before Chrome starts. There is a
    # small unavoidable race, handled by the CDP startup timeout.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((CDP_HOST, 0))
        return int(sock.getsockname()[1])


def profile_in_use(profile_dir: Path) -> tuple[bool, str]:
    """Check Windows process command lines for this exact user-data-dir."""
    if os.name != "nt":
        raise RuntimeError("Este protótipo foi preparado para Windows.")

    normalized = str(profile_dir.resolve()).replace("/", "\\").rstrip("\\").casefold()
    script = (
        "$target = "
        + json.dumps(normalized)
        + "; "
        + "$matches = Get-CimInstance Win32_Process | "
        + "Where-Object { $_.Name -ieq 'chrome.exe' -and "
        + "$_.CommandLine -and "
        + "$_.CommandLine.ToLower().Replace('/', '\\\\') -match "
        + "[regex]::Escape('--user-data-dir=' + $target) }; "
        + "$matches | Select-Object ProcessId,CommandLine | ConvertTo-Json -Compress"
    )

    completed = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            script,
        ],
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    if completed.returncode != 0:
        detail = completed.stderr.strip() or completed.stdout.strip()
        raise RuntimeError(
            "Não foi possível verificar se o perfil está em uso. "
            f"Verificação abortada por segurança. Detalhe: {detail}"
        )

    output = completed.stdout.strip()
    if not output:
        return False, ""

    try:
        data = json.loads(output)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            "A verificação de processos retornou um resultado inesperado; "
            "inicialização abortada por segurança."
        ) from exc

    entries = data if isinstance(data, list) else [data]
    descriptions = "\n".join(
        f"PID {entry.get('ProcessId')}: {entry.get('CommandLine', '')}"
        for entry in entries
    )
    return bool(entries), descriptions


def get_cdp_version(port: int) -> dict[str, Any] | None:
    url = f"http://{CDP_HOST}:{port}/json/version"
    try:
        with urllib.request.urlopen(url, timeout=1.5) as response:
            if response.status != 200:
                return None
            payload = json.loads(response.read().decode("utf-8"))
            return payload if isinstance(payload, dict) else None
    except (OSError, urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return None


async def wait_for_cdp(port: int, process: subprocess.Popen[bytes]) -> dict[str, Any]:
    deadline = time.monotonic() + CDP_STARTUP_TIMEOUT
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(
                f"O Chrome encerrou durante a inicialização (código {process.returncode})."
            )
        version = await asyncio.to_thread(get_cdp_version, port)
        if version and version.get("webSocketDebuggerUrl"):
            return version
        await asyncio.sleep(0.5)
    raise TimeoutError(
        f"Endpoint CDP não ficou disponível em {CDP_HOST}:{port} "
        f"após {CDP_STARTUP_TIMEOUT}s."
    )


def is_chatgpt_host(url: str) -> bool:
    try:
        return (urlparse(url).hostname or "").lower() in {
            "chatgpt.com",
            "www.chatgpt.com",
        }
    except ValueError:
        return False


async def page_snapshot(page: Any) -> tuple[str, str, bool, str]:
    url = page.url
    try:
        title = await page.title()
    except Exception:
        title = "<não disponível>"

    try:
        body_text = await page.locator("body").inner_text(timeout=5_000)
    except Exception:
        body_text = ""

    lower_text = body_text.lower()
    cloudflare = (
        "cloudflare" in lower_text
        or "verify you are human" in lower_text
        or "verifique se você é humano" in lower_text
        or "checking your browser" in lower_text
        or "just a moment" in lower_text
    )
    return url, title, cloudflare, body_text[:1200]


async def wait_for_user_and_chatgpt(page: Any) -> bool:
    log("Janela do Chrome aberta. Se o Cloudflare aparecer, conclua o desafio nela.")
    log("Quando terminar, volte a este terminal e pressione ENTER.")
    await asyncio.to_thread(input, "Pressione ENTER após concluir (ou para encerrar): ")

    deadline = time.monotonic() + CHATGPT_WAIT_TIMEOUT
    while time.monotonic() < deadline:
        if page.is_closed():
            raise RuntimeError("A página do Chrome foi fechada.")
        url, title, cloudflare, excerpt = await page_snapshot(page)
        if is_chatgpt_host(url) and not cloudflare:
            try:
                await page.locator(EDITOR_SELECTOR).first.wait_for(
                    state="visible",
                    timeout=5_000,
                )
                log(f"Composer do ChatGPT detectado. Título: {title!r}")
                return True
            except Exception:
                pass
        await asyncio.sleep(2)

    log("Não foi possível confirmar o acesso ao ChatGPT dentro do prazo.")
    log(f"URL observada: {page.url}")
    return False


async def main() -> int:
    if os.name != "nt":
        log("ERRO: este teste é exclusivo para Windows.")
        return 2
    if not CHROME_EXE.is_file():
        log(f"ERRO: Chrome não encontrado: {CHROME_EXE}")
        return 2
    if not PROFILE_DIR.is_dir():
        log(f"ERRO: perfil existente não encontrado: {PROFILE_DIR}")
        return 2

    in_use, details = await asyncio.to_thread(profile_in_use, PROFILE_DIR)
    if in_use:
        log("ABORTADO: o perfil .browser_profile já está sendo utilizado.")
        log(details)
        log("Feche somente a instância que estiver usando esse perfil e tente novamente.")
        return 2

    # Playwright is imported only after preflight checks.
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        log("ERRO: Playwright não está instalado no ambiente Python atual.")
        return 2

    port = find_free_port()
    process: subprocess.Popen[bytes] | None = None
    playwright = None
    browser = None
    result = 1

    command = [
        str(CHROME_EXE),
        f"--user-data-dir={PROFILE_DIR}",
        f"--remote-debugging-address={CDP_HOST}",
        f"--remote-debugging-port={port}",
        "--no-first-run",
        "--no-default-browser-check",
        "--start-maximized",
        CHATGPT_URL,
    ]

    try:
        log(f"Perfil: {PROFILE_DIR}")
        log(f"Chrome: {CHROME_EXE}")
        log(f"Endpoint CDP: http://{CDP_HOST}:{port}")
        log("Iniciando Chrome sem launch_persistent_context...")

        creation_flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        process = subprocess.Popen(
            command,
            cwd=str(PROJECT_ROOT),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creation_flags,
        )

        version = await wait_for_cdp(port, process)
        log(
            "CDP disponível: "
            f"{version.get('Browser', '<versão desconhecida>')}"
        )

        playwright = await async_playwright().start()
        browser = await playwright.chromium.connect_over_cdp(
            f"http://{CDP_HOST}:{port}",
            timeout=15_000,
        )
        log("Playwright conectado via CDP.")

        if not browser.contexts:
            raise RuntimeError("CDP conectou, mas nenhum contexto foi encontrado.")

        context = browser.contexts[0]
        pages = context.pages
        page = next((item for item in pages if is_chatgpt_host(item.url)), None)

        if page is None:
            page = pages[0] if pages else await context.new_page()
            await page.goto(
                CHATGPT_URL,
                wait_until="domcontentloaded",
                timeout=60_000,
            )

        log(f"Página selecionada: {page.url}")
        initial_ok = await wait_for_user_and_chatgpt(page)
        if not initial_ok:
            result = 1
        else:
            log("Acesso inicial confirmado. Recarregando para testar persistência...")
            await page.reload(
                wait_until="domcontentloaded",
                timeout=RELOAD_WAIT_TIMEOUT * 1_000,
            )

            try:
                await page.locator(EDITOR_SELECTOR).first.wait_for(
                    state="visible",
                    timeout=RELOAD_WAIT_TIMEOUT * 1_000,
                )
                url, title, cloudflare, _ = await page_snapshot(page)
                if is_chatgpt_host(url) and not cloudflare:
                    log(f"APROVADO: ChatGPT acessível após recarga. Título: {title!r}")
                    result = 0
                else:
                    log("REPROVADO: após recarga, a página não permaneceu autenticada.")
                    log(f"URL: {url}; Cloudflare detectado: {cloudflare}")
                    result = 1
            except Exception as exc:
                log(f"REPROVADO: composer não reapareceu após recarga: {exc}")
                log(f"URL final: {page.url}")
                result = 1

    except KeyboardInterrupt:
        log("Interrompido pelo usuário.")
        result = 130
    except Exception as exc:
        log(f"FALHA: {type(exc).__name__}: {exc}")
        result = 1
    finally:
        if browser is not None:
            try:
                # Disconnect the Playwright client; do not ask CDP to close
                # the browser before the owned process is cleaned up.
                await browser.close()
            except Exception as exc:
                log(f"Aviso ao desconectar Playwright: {exc}")

        if playwright is not None:
            try:
                await playwright.stop()
            except Exception as exc:
                log(f"Aviso ao encerrar Playwright: {exc}")

        if process is not None and process.poll() is None:
            log(f"Encerrando somente a árvore do processo iniciado pelo teste (PID {process.pid}).")
            try:
                # /T targets descendants of this exact PID, not all chrome.exe processes.
                completed = await asyncio.to_thread(
                    subprocess.run,
                    [
                        "taskkill.exe",
                        "/PID",
                        str(process.pid),
                        "/T",
                        "/F",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=20,
                    check=False,
                )
                if completed.returncode not in (0, 128):
                    log(
                        "Aviso: taskkill não confirmou o encerramento: "
                        + (completed.stderr.strip() or completed.stdout.strip())
                    )
            except Exception as exc:
                log(f"Aviso: não foi possível encerrar a árvore do Chrome: {exc}")

        if process is not None:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                log("Aviso: processo inicial ainda consta ativo após o encerramento.")

        log(f"Resultado do teste: {'APROVADO' if result == 0 else 'NÃO APROVADO'}")
    return result


if __name__ == "__main__":
    try:
        exit_code = asyncio.run(main())
    except KeyboardInterrupt:
        exit_code = 130
    raise SystemExit(exit_code)
