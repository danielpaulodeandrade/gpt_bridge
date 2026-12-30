import asyncio

from gpt_bridge.browser.gpt_web_client import GPTWebClient


async def main():
    default_client = GPTWebClient()
    print("URL padrão:", default_client._chat_url)

    existing_chat_url = input(
        "Informe a URL completa de um chat existente: "
    ).strip()

    chat_client = GPTWebClient(chat_url=existing_chat_url)

    print("URL selecionada:", chat_client._chat_url)

    try:
        GPTWebClient(chat_url="https://example.com")
        raise AssertionError("URL externa deveria ser rejeitada.")
    except ValueError:
        print("APROVADO: URL externa rejeitada.")

    try:
        print("Iniciando Chrome diretamente no chat...")
        await chat_client.start()

        print("URL aberta:", chat_client._page.url)

        await asyncio.to_thread(
            input,
            "Confirme que o chat correto foi aberto e pressione ENTER: ",
        )

    finally:
        await chat_client.stop()

    print("Teste finalizado.")


if __name__ == "__main__":
    asyncio.run(main())