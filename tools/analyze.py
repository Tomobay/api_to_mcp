"""analyze_openapi tool.

OpenAPI 仕様（URL またはファイル）を読み込み・検証・解析し、
エンドポイント一覧を Claude Code 向けのテキストに整形して返す。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import yaml

from tools.openapi_parser import ParsedAPI, parse_spec, validate_spec

# URL 取得のタイムアウト（秒）
_FETCH_TIMEOUT = 30.0


async def analyze_openapi(source: str) -> str:
    """OpenAPI 仕様を解析してテキストサマリを返す。

    Args:
        source: OpenAPI 仕様の URL またはローカルファイルパス。

    Returns:
        エンドポイント一覧・スキーマを含む Markdown テキスト。
    """
    spec = await _load_spec(source)
    validate_spec(spec)
    parsed = parse_spec(spec)
    return format_analysis(parsed)


async def _load_spec(source: str) -> dict[str, Any]:
    """source を URL かファイルパスか判定して dict をロードする。

    Raises:
        ValueError: 取得・パースに失敗した場合（日本語メッセージ）。
    """
    if source.startswith(("http://", "https://")):
        text = await _fetch_url(source)
    else:
        text = _read_file(source)
    return _parse_text(text)


async def _fetch_url(url: str) -> str:
    try:
        async with httpx.AsyncClient(timeout=_FETCH_TIMEOUT) as client:
            response = await client.get(url, follow_redirects=True)
            response.raise_for_status()
            return response.text
    except httpx.HTTPError as exc:
        raise ValueError(f"URL の取得に失敗しました（{url}）: {exc}") from exc


def _read_file(path_str: str) -> str:
    path = Path(path_str)
    if not path.is_file():
        raise ValueError(f"ファイルが見つかりません: {path_str}")
    return path.read_text(encoding="utf-8")


def _parse_text(text: str) -> dict[str, Any]:
    """JSON / YAML いずれかとしてパースする（YAML は JSON のスーパーセット）。"""
    try:
        loaded = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ValueError(f"仕様の解析に失敗しました（JSON/YAML 不正）: {exc}") from exc
    if not isinstance(loaded, dict):
        raise ValueError("仕様のトップレベルが object ではありません")
    return loaded


def format_analysis(parsed: ParsedAPI) -> str:
    """ParsedAPI を Claude Code 向けの Markdown に整形する。

    末尾に機械可読な JSON ブロックを付け、generate_skill の
    selected_endpoints をそのまま構築できるようにする。
    """
    lines = [
        f"# {parsed.title} (v{parsed.version})",
        "",
        f"- Base URL: {parsed.base_url or '（未指定）'}",
        f"- エンドポイント数: {len(parsed.endpoints)}",
        "",
        "## エンドポイント一覧",
        "",
    ]
    for ep in parsed.endpoints:
        summary = ep.summary or "（概要なし）"
        lines.append(f"### {ep.method} {ep.path}")
        lines.append(f"- 概要: {summary}")
        if ep.operation_id:
            lines.append(f"- operationId: {ep.operation_id}")
        if ep.parameters:
            names = ", ".join(p.get("name", "?") for p in ep.parameters)
            lines.append(f"- パラメータ: {names}")
        if ep.request_body is not None:
            lines.append("- リクエストボディ: あり")
        lines.append("")

    # 機械可読ブロック（Claude が selected_endpoints を組み立てる用）
    machine = [
        {
            "method": ep.method,
            "path": ep.path,
            "operation_id": ep.operation_id,
            "summary": ep.summary,
            "parameters": ep.parameters,
            "request_body": ep.request_body,
        }
        for ep in parsed.endpoints
    ]
    lines.append("## 構造化データ（selected_endpoints 用）")
    lines.append("```json")
    lines.append(json.dumps(machine, ensure_ascii=False, indent=2))
    lines.append("```")
    return "\n".join(lines)
