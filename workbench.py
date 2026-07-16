#!/usr/bin/env python3
"""Isolated, local-first AI-readable Obsidian workbench MVP.

The CLI uses a compact metadata index to find a few candidate notes, then reads
only those notes when answering. It never knows about the user's real Vault.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


APP_DIR = Path(__file__).resolve().parent
DEFAULT_VAULT = APP_DIR / "sample_vault"
INDEX_DIR = ".ai-workbench"
INDEX_FILE = "index.json"

REQUIRED_FIELDS: dict[str, tuple[str, ...]] = {
    "project_index": ("title", "project_id", "status", "updated", "summary"),
    "decision": (
        "title",
        "project_id",
        "status",
        "version",
        "stability",
        "source_ids",
        "summary",
    ),
    "source": ("title", "source_id", "source_url", "accessed", "summary"),
    "task": ("title", "project_id", "status", "summary"),
}


class WorkbenchError(Exception):
    """A user-facing workbench error."""


@dataclass(frozen=True)
class Note:
    path: Path
    relative_path: str
    metadata: dict[str, Any]
    body: str


def parse_scalar(raw: str) -> Any:
    value = raw.strip()
    if not value:
        return ""
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        return [parse_scalar(item) for item in inner.split(",")]
    if (value.startswith('"') and value.endswith('"')) or (
        value.startswith("'") and value.endswith("'")
    ):
        return value[1:-1]
    if value.lower() in {"true", "false"}:
        return value.lower() == "true"
    return value


def parse_frontmatter(text: str, path: Path) -> tuple[dict[str, Any], str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise WorkbenchError(f"缺少 frontmatter: {path}")

    try:
        closing = next(i for i, line in enumerate(lines[1:], 1) if line.strip() == "---")
    except StopIteration as exc:
        raise WorkbenchError(f"frontmatter 未闭合: {path}") from exc

    metadata: dict[str, Any] = {}
    for line_number, line in enumerate(lines[1:closing], 2):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if ":" not in line:
            raise WorkbenchError(f"frontmatter 格式错误: {path}:{line_number}")
        key, raw_value = line.split(":", 1)
        key = key.strip()
        if not key:
            raise WorkbenchError(f"frontmatter 空键: {path}:{line_number}")
        metadata[key] = parse_scalar(raw_value)
    return metadata, "\n".join(lines[closing + 1 :]).strip()


def load_note(path: Path, vault: Path) -> Note:
    text = path.read_text(encoding="utf-8")
    metadata, body = parse_frontmatter(text, path)
    return Note(path=path, relative_path=path.relative_to(vault).as_posix(), metadata=metadata, body=body)


def markdown_paths(vault: Path) -> list[Path]:
    return sorted(
        path
        for path in vault.rglob("*.md")
        if INDEX_DIR not in path.relative_to(vault).parts and not any(part.startswith(".") for part in path.relative_to(vault).parts)
    )


def headings(body: str) -> list[str]:
    return [match.group(1).strip() for match in re.finditer(r"^#{1,6}\s+(.+)$", body, re.MULTILINE)]


def as_list(value: Any) -> list[str]:
    if value in (None, ""):
        return []
    if isinstance(value, list):
        return [str(item) for item in value]
    return [str(value)]


def index_entry(note: Note) -> dict[str, Any]:
    meta = note.metadata
    # Deliberately retain metadata and headings, not the note body. Queries use
    # this compact representation; full text is opened only for final candidates.
    return {
        "path": note.relative_path,
        "title": str(meta.get("title", note.path.stem)),
        "doc_type": str(meta.get("doc_type", "note")),
        "project_id": str(meta.get("project_id", "")),
        "status": str(meta.get("status", "")),
        "version": str(meta.get("version", "")),
        "stability": str(meta.get("stability", "")),
        "updated": str(meta.get("updated", meta.get("accessed", ""))),
        "summary": str(meta.get("summary", "")),
        "tags": as_list(meta.get("tags")),
        "source_id": str(meta.get("source_id", "")),
        "source_ids": as_list(meta.get("source_ids")),
        "source_url": str(meta.get("source_url", "")),
        "headings": headings(note.body),
    }


def build_index(vault: Path) -> dict[str, Any]:
    ensure_vault(vault)
    entries = [index_entry(load_note(path, vault)) for path in markdown_paths(vault)]
    payload = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "vault_root": ".",
        "note_count": len(entries),
        "entries": entries,
    }
    target_dir = vault / INDEX_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    (target_dir / INDEX_FILE).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return payload


def ensure_vault(vault: Path) -> None:
    try:
        vault.resolve().relative_to(APP_DIR)
    except ValueError as exc:
        raise WorkbenchError(
            f"隔离策略拒绝项目目录外的 Vault: {vault.resolve()}"
        ) from exc
    if not vault.exists() or not vault.is_dir():
        raise WorkbenchError(f"示例 Vault 不存在: {vault}")


def load_index(vault: Path, auto_build: bool = True) -> dict[str, Any]:
    ensure_vault(vault)
    target = vault / INDEX_DIR / INDEX_FILE
    if not target.exists():
        if not auto_build:
            raise WorkbenchError("索引不存在，请先运行 index")
        return build_index(vault)
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise WorkbenchError(f"索引无法读取: {target}") from exc
    if payload.get("schema_version") != 1 or not isinstance(payload.get("entries"), list):
        raise WorkbenchError("索引版本无效，请重新运行 index")
    return payload


def terms(text: str) -> Counter[str]:
    normalized = text.casefold()
    found: list[str] = re.findall(r"[a-z0-9][a-z0-9_-]*", normalized)
    for run in re.findall(r"[\u3400-\u9fff]+", normalized):
        found.extend(run[index : index + 2] for index in range(max(0, len(run) - 1)))
        found.extend(run[index : index + 3] for index in range(max(0, len(run) - 2)))
    return Counter(found)


def field_score(query_terms: Counter[str], text: str, weight: float) -> float:
    candidate_terms = terms(text)
    return sum(min(count, candidate_terms[token]) * weight for token, count in query_terms.items())


def score_entry(entry: dict[str, Any], query: str) -> float:
    query_terms = terms(query)
    score = 0.0
    score += field_score(query_terms, str(entry.get("title", "")), 5.0)
    score += field_score(query_terms, str(entry.get("project_id", "")), 4.0)
    score += field_score(query_terms, str(entry.get("summary", "")), 2.0)
    score += field_score(query_terms, " ".join(entry.get("tags", [])), 2.5)
    score += field_score(query_terms, " ".join(entry.get("headings", [])), 1.0)
    query_folded = query.casefold()
    for exact in (str(entry.get("title", "")), str(entry.get("project_id", ""))):
        if exact and exact.casefold() in query_folded:
            score += 12.0
    return score


def ranked_entries(entries: Iterable[dict[str, Any]], query: str) -> list[tuple[float, dict[str, Any]]]:
    ranked = [(score_entry(entry, query), entry) for entry in entries]
    return sorted(ranked, key=lambda item: (-item[0], item[1]["path"]))


def detect_project(entries: list[dict[str, Any]], query: str, requested: str | None) -> dict[str, Any]:
    projects = [entry for entry in entries if entry.get("doc_type") == "project_index"]
    if requested:
        needle = requested.casefold()
        exact = [
            entry
            for entry in projects
            if needle in {str(entry.get("project_id", "")).casefold(), str(entry.get("title", "")).casefold()}
        ]
        if exact:
            return exact[0]
        partial = [
            entry
            for entry in projects
            if needle in str(entry.get("project_id", "")).casefold()
            or needle in str(entry.get("title", "")).casefold()
        ]
        if partial:
            return partial[0]
        raise WorkbenchError(f"找不到项目: {requested}")
    if not projects:
        raise WorkbenchError("索引中没有 project_index 笔记")
    score, project = ranked_entries(projects, query)[0]
    if score <= 0:
        raise WorkbenchError("问题中未识别到项目；请使用 --project 指定 project_id")
    return project


def intent_bonus(entry: dict[str, Any], query: str) -> float:
    query_folded = query.casefold()
    doc_type = entry.get("doc_type")
    bonus = {"project_index": 8.0, "decision": 5.0, "task": 4.0, "source": 3.0}.get(doc_type, 0.0)
    if doc_type == "decision" and any(word in query_folded for word in ("结论", "决定", "为什么", "边界")):
        bonus += 12.0
    if doc_type == "task" and any(word in query_folded for word in ("待办", "下一步", "计划", "还要")):
        bonus += 12.0
    if doc_type == "source" and any(word in query_folded for word in ("来源", "依据", "引用")):
        bonus += 12.0
    return bonus


def project_candidates(
    entries: list[dict[str, Any]], project: dict[str, Any], query: str, limit: int
) -> list[tuple[float, dict[str, Any]]]:
    project_id = project.get("project_id")
    source_ids = set(project.get("source_ids", []))
    relevant: list[dict[str, Any]] = []
    for entry in entries:
        same_project = entry.get("project_id") == project_id
        linked_source = entry.get("doc_type") == "source" and (
            entry.get("source_id") in source_ids or project_id in entry.get("tags", [])
        )
        if same_project or linked_source:
            relevant.append(entry)
    ranked = [
        (score_entry(entry, query) + intent_bonus(entry, query), entry) for entry in relevant
    ]
    return sorted(ranked, key=lambda item: (-item[0], item[1]["path"]))[:limit]


def safe_note_path(vault: Path, relative: str) -> Path:
    ensure_vault(vault)
    vault_resolved = vault.resolve()
    candidate = (vault / relative).resolve()
    try:
        candidate.relative_to(vault_resolved)
    except ValueError as exc:
        raise WorkbenchError("拒绝读取示例 Vault 之外的路径") from exc
    if candidate.suffix.lower() != ".md" or not candidate.is_file():
        raise WorkbenchError(f"笔记不存在: {relative}")
    return candidate


def section(body: str, names: tuple[str, ...]) -> str:
    lines = body.splitlines()
    capture = False
    result: list[str] = []
    for line in lines:
        heading = re.match(r"^(#{1,6})\s+(.+)$", line)
        if heading:
            title = heading.group(2).strip()
            if title in names:
                capture = True
                continue
            if capture:
                break
        elif capture:
            result.append(line)
    return "\n".join(result).strip()


def compact_lines(text: str, limit: int = 4) -> list[str]:
    result: list[str] = []
    for raw in text.splitlines():
        line = re.sub(r"^\s*(?:[-*]|\d+\.)\s*", "", raw).strip()
        if line and not line.startswith("<!--"):
            result.append(line)
        if len(result) >= limit:
            break
    return result


def answer_from_notes(project: dict[str, Any], notes: list[Note]) -> str:
    project_note = next((note for note in notes if note.metadata.get("doc_type") == "project_index"), None)
    decision_notes = [
        note
        for note in notes
        if note.metadata.get("doc_type") == "decision" and note.metadata.get("stability") == "stable"
    ]
    task_notes = [note for note in notes if note.metadata.get("doc_type") == "task"]
    source_notes = [note for note in notes if note.metadata.get("doc_type") == "source"]

    lines = [f"项目：{project.get('title')}", f"状态：{project.get('status') or '未标注'}"]
    if project_note:
        current = compact_lines(section(project_note.body, ("当前状态", "状态")), limit=3)
        if current:
            lines.append("当前状态：" + "；".join(current))

    conclusions: list[str] = []
    for note in decision_notes:
        extracted = compact_lines(section(note.body, ("稳定结论", "结论", "决定")), limit=4)
        conclusions.extend(extracted or [str(note.metadata.get("summary", ""))])
    if conclusions:
        lines.append("稳定结论：")
        lines.extend(f"- {item}" for item in conclusions if item)

    todos: list[str] = []
    for note in task_notes:
        todos.extend(
            match.group(1).strip()
            for match in re.finditer(r"^\s*[-*]\s+\[ \]\s+(.+)$", note.body, re.MULTILINE)
        )
    if todos:
        lines.append("下一步：")
        lines.extend(f"- {item}" for item in todos[:5])

    if source_notes:
        lines.append("来源：")
        for note in source_notes:
            title = note.metadata.get("title", note.path.stem)
            url = note.metadata.get("source_url", "")
            lines.append(f"- [{title}]({url})（本地来源笔记：{note.relative_path}）")
    else:
        lines.append("来源：本次读取上限内没有来源笔记；请提高 --max-reads。")
    return "\n".join(lines)


def validate_vault(vault: Path) -> list[str]:
    ensure_vault(vault)
    errors: list[str] = []
    notes: list[Note] = []
    for path in markdown_paths(vault):
        try:
            notes.append(load_note(path, vault))
        except WorkbenchError as exc:
            errors.append(str(exc))

    source_ids: set[str] = set()
    for note in notes:
        doc_type = str(note.metadata.get("doc_type", ""))
        if doc_type not in REQUIRED_FIELDS:
            errors.append(f"{note.relative_path}: 未知 doc_type={doc_type!r}")
            continue
        for field in REQUIRED_FIELDS[doc_type]:
            if note.metadata.get(field) in (None, "", []):
                errors.append(f"{note.relative_path}: 缺少字段 {field}")
        if doc_type == "source" and note.metadata.get("source_id"):
            source_ids.add(str(note.metadata["source_id"]))
        if doc_type == "task" and not re.search(r"^\s*[-*]\s+\[[ xX]\]", note.body, re.MULTILINE):
            errors.append(f"{note.relative_path}: task 笔记没有 Markdown checkbox")

    for note in notes:
        for source_id in as_list(note.metadata.get("source_ids")):
            if source_id not in source_ids:
                errors.append(f"{note.relative_path}: 找不到来源 {source_id}")
    return errors


def cmd_index(args: argparse.Namespace) -> int:
    payload = build_index(args.vault)
    target = args.vault / INDEX_DIR / INDEX_FILE
    print(f"索引完成：{payload['note_count']} 篇笔记")
    print(f"索引文件：{target}")
    print("索引内容：frontmatter + 标题层级；不保存笔记正文")
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    payload = load_index(args.vault)
    ranked = [(score, entry) for score, entry in ranked_entries(payload["entries"], args.query) if score > 0]
    print(f"候选检索（仅索引，最多 {args.limit} 条）：")
    for number, (score, entry) in enumerate(ranked[: args.limit], 1):
        print(f"{number}. [{entry['doc_type']}] {entry['title']} | score={score:.1f} | {entry['path']}")
        print(f"   {entry.get('summary', '')}")
    if not ranked:
        print("未找到候选。")
    return 0


def cmd_read(args: argparse.Namespace) -> int:
    path = safe_note_path(args.vault, args.path)
    print(path.read_text(encoding="utf-8"))
    return 0


def cmd_ask(args: argparse.Namespace) -> int:
    payload = load_index(args.vault)
    entries = payload["entries"]
    project = detect_project(entries, args.question, args.project)
    candidates = project_candidates(entries, project, args.question, args.candidate_limit)
    print(f"问题：{args.question}")
    print(f"识别项目：{project['title']} ({project['project_id']})")
    print(f"\n候选检索（仅索引，最多 {args.candidate_limit} 条）：")
    for number, (score, entry) in enumerate(candidates, 1):
        print(f"{number}. [{entry['doc_type']}] {entry['title']} | score={score:.1f} | {entry['path']}")

    selected = candidates[: args.max_reads]
    print(f"\n按需读取（最多 {args.max_reads} 篇）：")
    notes: list[Note] = []
    for _, entry in selected:
        path = safe_note_path(args.vault, entry["path"])
        note = load_note(path, args.vault)
        notes.append(note)
        print(f"- {note.relative_path}")

    print("\n回答：")
    print(answer_from_notes(project, notes))
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    errors = validate_vault(args.vault)
    if errors:
        print("验证失败：")
        for error in errors:
            print(f"- {error}")
        return 1
    print(f"验证通过：{len(markdown_paths(args.vault))} 篇笔记，frontmatter 与来源引用均有效")
    print(f"隔离根目录：{args.vault.resolve()}")
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    print("=== 1/3 建立紧凑索引 ===")
    cmd_index(args)
    print("\n=== 2/3 验证示例 Vault ===")
    if cmd_validate(args):
        return 1
    print("\n=== 3/3 问一个项目 ===")
    return cmd_ask(args)


def parser() -> argparse.ArgumentParser:
    main = argparse.ArgumentParser(description="隔离的 AI 可读 Obsidian 工作台")
    main.add_argument(
        "--vault",
        type=lambda value: Path(value).expanduser().resolve(),
        default=DEFAULT_VAULT,
        help=f"只处理这个 Vault（默认：{DEFAULT_VAULT}）",
    )
    sub = main.add_subparsers(dest="command", required=True)

    index_parser = sub.add_parser("index", help="建立紧凑项目索引")
    index_parser.set_defaults(func=cmd_index)

    search_parser = sub.add_parser("search", help="仅从索引返回少量候选")
    search_parser.add_argument("query")
    search_parser.add_argument("--limit", type=int, default=5)
    search_parser.set_defaults(func=cmd_search)

    read_parser = sub.add_parser("read", help="按相对路径读取一篇笔记")
    read_parser.add_argument("path")
    read_parser.set_defaults(func=cmd_read)

    ask_parser = sub.add_parser("ask", help="候选检索后按需读取并回答")
    ask_parser.add_argument("question")
    ask_parser.add_argument("--project", help="可选：明确指定 project_id 或项目标题")
    ask_parser.add_argument("--candidate-limit", type=int, default=5)
    ask_parser.add_argument("--max-reads", type=int, default=4)
    ask_parser.set_defaults(func=cmd_ask)

    validate_parser = sub.add_parser("validate", help="验证 frontmatter、待办和来源引用")
    validate_parser.set_defaults(func=cmd_validate)

    demo_parser = sub.add_parser("demo", help="一键运行索引、验证和问答演示")
    demo_parser.add_argument(
        "--question",
        default="Obsidian AI 工作台目前有哪些稳定结论和下一步？",
    )
    demo_parser.add_argument("--project", default=None)
    demo_parser.add_argument("--candidate-limit", type=int, default=5)
    demo_parser.add_argument("--max-reads", type=int, default=4)
    demo_parser.set_defaults(func=cmd_demo)
    return main


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if getattr(args, "limit", 1) < 1 or getattr(args, "candidate_limit", 1) < 1:
        raise WorkbenchError("候选数量必须大于 0")
    if getattr(args, "max_reads", 1) < 1:
        raise WorkbenchError("读取数量必须大于 0")
    return int(args.func(args))


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except WorkbenchError as error:
        print(f"错误：{error}", file=sys.stderr)
        raise SystemExit(2)
