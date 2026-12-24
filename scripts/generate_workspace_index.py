
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_FILE = ROOT / "workspace-index.txt"


EXCLUDED_DIRS = {
    ".venv",
    ".browser_profile",
    ".git",
    "__pycache__",
    "captures",
    "audit",
    "session",
}


EXCLUDED_FILES = {
    ".env",
}


ALLOWED_ENV_FILES = {
    ".env.example",
}


def should_exclude_directory(name: str) -> bool:
    normalized = name.lower()

    if normalized in EXCLUDED_DIRS:
        return True

    if normalized.startswith(".venv"):
        return True

    if normalized == ".env" or normalized.startswith(".env."):
        return True

    return False


def should_exclude_file(name: str) -> bool:
    normalized = name.lower()

    if normalized in ALLOWED_ENV_FILES:
        return False

    if normalized in EXCLUDED_FILES:
        return True

    if normalized.startswith(".env."):
        return True

    if normalized.endswith(".pyc"):
        return True

    return False


def generate_tree(directory: Path) -> tuple[list[str], int, int]:
    lines: list[str] = []
    file_count = 0
    directory_count = 0

    def walk(current: Path, prefix: str = "") -> None:
        nonlocal file_count, directory_count

        try:
            entries = list(os.scandir(current))
        except OSError as error:
            lines.append(f"{prefix}[erro ao acessar: {error}]")
            return

        valid_entries = []

        for entry in entries:
            name = entry.name

            # Não seguir links simbólicos para fora do workspace.
            if entry.is_symlink():
                continue

            if entry.is_dir(follow_symlinks=False):
                if should_exclude_directory(name):
                    continue

                valid_entries.append((entry, True))

            elif entry.is_file(follow_symlinks=False):
                if should_exclude_file(name):
                    continue

                if (current / name) == OUTPUT_FILE:
                    continue

                valid_entries.append((entry, False))

        # Diretórios primeiro; depois, arquivos em ordem alfabética.
        valid_entries.sort(
            key=lambda item: (
                not item[1],
                item[0].name.casefold(),
            )
        )

        for index, (entry, is_directory) in enumerate(valid_entries):
            is_last = index == len(valid_entries) - 1

            connector = "└── " if is_last else "├── "
            lines.append(f"{prefix}{connector}{entry.name}{'/' if is_directory else ''}")

            if is_directory:
                directory_count += 1

                extension = "    " if is_last else "│   "
                walk(Path(entry.path), prefix + extension)
            else:
                file_count += 1

    walk(directory)

    return lines, file_count, directory_count


def main() -> None:
    if not ROOT.is_dir():
        raise RuntimeError(f"Workspace não encontrado: {ROOT}")

    tree, file_count, directory_count = generate_tree(ROOT)

    content = [
        f"WORKSPACE: {ROOT.name}",
        f"DIRECTORIES: {directory_count}",
        f"FILES: {file_count}",
        "",
        f"{ROOT.name}/",
        *tree,
        "",
    ]

    OUTPUT_FILE.write_text(
        "\n".join(content),
        encoding="utf-8",
    )

    print("Índice atualizado com sucesso.")
    print(f"Workspace: {ROOT}")
    print(f"Arquivo: {OUTPUT_FILE}")
    print(f"Diretórios: {directory_count}")
    print(f"Arquivos: {file_count}")


if __name__ == "__main__":
    main()
