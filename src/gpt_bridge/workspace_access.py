
import ntpath
import re
from pathlib import Path


def normalize_windows_path(value):
    value = value.strip()

    if re.match(r"^/[A-Za-z]:[/\\]", value):
        value = value[1:]

    value = value.replace("/", "\\")

    if "\x00" in value:
        raise ValueError("Caminho contém caractere nulo.")

    # Nesta versão, aceitamos caminhos em unidades locais.
    if value.startswith("\\\\"):
        raise ValueError("Caminhos UNC não são suportados nesta versão.")

    drive, tail = ntpath.splitdrive(value)

    if drive:
        if not re.fullmatch(r"[A-Za-z]:", drive):
            raise ValueError("Unidade inválida.")
        if not tail.startswith("\\"):
            raise ValueError("Caminho com unidade deve ser absoluto.")
    elif value.startswith("\\"):
        raise ValueError("Caminho sem unidade não pode começar com barra.")

    # Impede caminhos de fluxos alternativos, como arquivo.txt:stream.
    if ":" in tail:
        raise ValueError("Dois-pontos não permitido no nome do arquivo.")

    return ntpath.normpath(value)


def resolve_requested_file(prompt, workspace):
    # Caminhos explícitos com espaços devem usar crases ou aspas.
    quoted = [
        match.group(1) or match.group(2)
        for match in re.finditer(
            r'`([^`\r\n]+)`|"([^"\r\n]+)"',
            prompt,
        )
    ]

    candidates = []

    for value in quoted:
        value = value.strip()

        if (
            "/" in value
            or "\\" in value
            or value.casefold() == ".env"
            or value.casefold().startswith(".env.")
            or re.fullmatch(r"[\w.-]+\.[A-Za-z0-9_-]+", value)
        ):
            candidates.append(normalize_windows_path(value))

    if not candidates:
        if re.search(
            r"(?<![\w./\\:-])README\.md(?![\w./\\-])",
            prompt,
            flags=re.IGNORECASE,
        ):
            candidates = ["README.md"]

    unique = {
        ntpath.normcase(value): value
        for value in candidates
    }

    if not unique:
        return None

    if len(unique) != 1:
        raise ValueError(
            "Indique no máximo um arquivo. Para um caminho completo "
            "ou outro arquivo relativo, coloque o caminho entre crases."
        )

    requested = next(iter(unique.values()))

    path_parts = re.split(r"[\\/]+", requested)

    for part in path_parts:
        normalized_part = part.casefold()

        if (
            normalized_part == ".env"
            or (
                normalized_part.startswith(".env.")
                and normalized_part != ".env.example"
            )
        ):
            raise ValueError(
                "Leitura de arquivos .env e .env.* não é permitida."
            )

    explicit_absolute = ntpath.isabs(requested)
    workspace_path = None

    if not explicit_absolute:
        if not workspace:
            raise ValueError(
                "Workspace ausente para resolver caminho relativo. "
                "Informe o caminho absoluto entre crases."
            )

        workspace_path = Path(workspace).resolve(strict=True)

        if not workspace_path.is_dir():
            raise ValueError("Workspace não é um diretório.")

        target_text = ntpath.join(str(workspace_path), requested)
    else:
        # O alvo absoluto vem diretamente do pedido humano.
        target_text = requested

    target = Path(target_text).resolve(strict=True)

    if not target.is_file():
        raise ValueError("O alvo não é um arquivo regular.")

    if (
        not explicit_absolute
        and not target.is_relative_to(workspace_path)
    ):
        raise ValueError("Caminho relativo saiu do workspace.")

    return {
        "file_path": str(target),
        "workspace_root": (
            str(workspace_path)
            if workspace_path is not None
            else workspace
        ),
        "explicit_absolute": explicit_absolute,
    }
