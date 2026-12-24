from __future__ import annotations

import difflib
import re
import unicodedata
from pathlib import Path


TREE_LINE_RE = re.compile(
    r"^(?P<prefix>(?:│   |    )*)"
    r"(?:├── |└── )"
    r"(?P<name>.+?)\s*$"
)


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.casefold())
    value = "".join(
        char for char in value
        if not unicodedata.combining(char)
    )
    return re.sub(r"[^a-z0-9]+", "", value)


def parse_workspace_index(index_path: str | Path) -> list[str]:
    index_path = Path(index_path)
    content = index_path.read_text(encoding="utf-8-sig")

    directories: dict[int, str] = {}
    files: list[str] = []

    for line in content.splitlines():
        match = TREE_LINE_RE.match(line)

        if not match:
            continue

        prefix = match.group("prefix")
        name = match.group("name").strip()

        depth = len(prefix) // 4 + 1

        for level in list(directories):
            if level >= depth:
                del directories[level]

        parent = directories.get(depth - 1, "")

        if name.endswith("/"):
            directory = name.rstrip("/")
            path = f"{parent}/{directory}".strip("/")
            directories[depth] = path
        else:
            path = f"{parent}/{name}".strip("/")
            files.append(path)

    return files


def search_workspace_files(
    query: str,
    index_path: str | Path,
    limit: int = 10,
    fuzzy_threshold: float = 0.72,
) -> list[dict]:
    query_normalized = normalize(query)

    if not query_normalized:
        return []

    files = parse_workspace_index(index_path)
    results = []

    for file_path in files:
        filename = Path(file_path).name
        stem = Path(filename).stem

        normalized_name = normalize(filename)
        normalized_stem = normalize(stem)
        normalized_path = normalize(file_path)

        if query_normalized in {
            normalized_name,
            normalized_stem,
        }:
            score = 1.0
            match_type = "exact"

        elif (
            query_normalized in normalized_name
            or query_normalized in normalized_path
        ):
            score = 0.90
            match_type = "partial"

        elif all(
            token in normalized_path
            for token in re.findall(r"[a-z0-9]+", query.casefold())
        ):
            score = 0.85
            match_type = "tokens"

        else:
            similarity = max(
                difflib.SequenceMatcher(
                    None, query_normalized, normalized_stem
                ).ratio(),
                difflib.SequenceMatcher(
                    None, query_normalized, normalized_name
                ).ratio(),
            )

            if similarity < fuzzy_threshold:
                continue

            score = similarity
            match_type = "fuzzy"

        results.append({
            "path": file_path,
            "score": round(score, 3),
            "match_type": match_type,
        })

    results.sort(
        key=lambda item: (
            -item["score"],
            item["path"].casefold(),
        )
    )

    return results[:limit]

def classify_search_results(
    results: list[dict],
    min_score: float = 0.88,
    min_margin: float = 0.08,
) -> dict:
    if not results:
        return {
            "status": "not_found",
            "selection": None,
            "candidates": [],
        }

    if len(results) == 1:
        result = results[0]

        if result["score"] >= min_score:
            return {
                "status": "selected",
                "selection": result,
                "candidates": results,
            }

    first = results[0]
    second = results[1] if len(results) > 1 else None

    if (
        first["score"] >= min_score
        and second is not None
        and first["score"] - second["score"] >= min_margin
    ):
        return {
            "status": "selected",
            "selection": first,
            "candidates": results,
        }

    return {
        "status": "ambiguous",
        "selection": None,
        "candidates": results,
    }

def extract_search_query(prompt: str) -> str:
    quoted = [
        match.group(1) or match.group(2)
        for match in re.finditer(
            r'`([^`\r\n]+)`|"([^"\r\n]+)"',
            prompt,
        )
    ]

    for value in quoted:
        value = value.strip()
        if value:
            return value

    # Arquivos com extensão, inclusive caminhos relativos.
    path_pattern = (
        r"(?<![\w.-])"
        r"(?:[A-Za-z0-9_.-]+[\\/])*"
        r"[A-Za-z0-9_.-]+\.[A-Za-z0-9_-]+"
        r"(?![\w-])"
    )

    match = re.search(path_pattern, prompt)
    if match:
        return match.group(0).rstrip(".,;:!?)]}")

    # Nomes sem extensão após indicação explícita.
    patterns = [
        r"\b(?:arquivo|ficheiro)\s+([^\s,;:]+)",
        r"\b(?:documento)\s+([^\s,;:]+)",
    ]

    for pattern in patterns:
        match = re.search(pattern, prompt, re.IGNORECASE)
        if match:
            return match.group(1).strip("`'\".,;:")

    return prompt.strip()