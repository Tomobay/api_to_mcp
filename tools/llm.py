"""LLM 補完モジュール（オプション・ハイブリッド生成用）.

デフォルトの生成は決定論的なテンプレート展開で行う。
このモジュールは「説明文の自然言語ブラッシュアップ」など、
LLM が向く部分のみを担当し、以下の場合は安全に no-op で劣化する:

- ANTHROPIC_API_KEY が未設定
- anthropic パッケージが import できない
- API 呼び出しが失敗した

これにより、API キーなしでもジェネレータ全体は動作する。
"""

from __future__ import annotations

import ast
import os
import textwrap
from typing import Any

# 補完を有効化する環境変数（"1" / "true" で ON）
_USE_LLM_ENV = "MCP_GENERATOR_USE_LLM"
_MODEL = "claude-opus-4-8"


def is_enabled() -> bool:
    """LLM 補完が有効かを返す（フラグ ON かつ APIキー存在）。"""
    flag = os.environ.get(_USE_LLM_ENV, "").lower() in ("1", "true", "yes")
    has_key = bool(os.environ.get("ANTHROPIC_API_KEY"))
    return flag and has_key


def refine_description(purpose: str, fallback: str) -> str:
    """purpose を簡潔な説明文に整える。失敗時は fallback を返す。

    Args:
        purpose: ユーザーが入力した業務目的。
        fallback: LLM が使えない場合に返すデフォルト文字列。

    Returns:
        ブラッシュアップ済み説明、または fallback。
    """
    if not is_enabled():
        return fallback
    try:
        import anthropic

        client = anthropic.Anthropic()
        message = client.messages.create(
            model=_MODEL,
            max_tokens=200,
            messages=[
                {
                    "role": "user",
                    "content": (
                        "次の業務目的を、MCPツールの説明文として1文に簡潔化してください。"
                        f"説明文のみ返してください:\n\n{purpose}"
                    ),
                }
            ],
        )
        text = "".join(
            block.text for block in message.content if block.type == "text"
        ).strip()
        return text or fallback
    except Exception:  # noqa: BLE001 - LLM はベストエフォート。失敗時は無視
        return fallback


def generate_orchestration(
    skill: dict[str, Any], tools: list[dict[str, Any]]
) -> str | None:
    """bundled モードのオーケストレーション本体を生成する。

    複数エンドポイントを束ねる業務ロジックは決定論的に導けないため、
    有効時のみ LLM で生成する。生成コードは構文検証し、
    不正なら None を返して呼び出し側の決定論的フォールバックに委ねる。

    Args:
        skill: Skill 定義 dict（purpose/inputs/outputs/error_handling）。
        tools: build_tool_context の結果（利用可能なヘルパー情報）。

    Returns:
        4 スペースインデント済みの Python コード断片（`result` を文字列で
        セットする）。LLM 無効・失敗・構文不正時は None。
    """
    if not is_enabled():
        return None
    helpers = "\n".join(
        f"- await _call_{t['name']}(args) -> str  # {t['description']}"
        for t in tools
    )
    prompt = (
        "あなたは MCP サーバーの業務ロジックを書くエンジニアです。\n"
        "以下のヘルパー関数（呼び出すと API レスポンス本文の文字列を返す）を使い、\n"
        "業務目的を満たすオーケストレーションを Python で書いてください。\n\n"
        f"## 利用可能なヘルパー\n{helpers}\n\n"
        f"## 業務目的\n{skill.get('description', '')}\n"
        f"## 入力\n{skill.get('inputs', '')}\n"
        f"## 出力\n{skill.get('outputs', '')}\n"
        f"## エラー時\n{skill.get('error_handling', '')}\n\n"
        "## 制約\n"
        "- 入力は `args: dict[str, Any]` から取得する\n"
        "- 最終出力を文字列で変数 `result` に代入する\n"
        "- import 文や関数定義は書かない。関数本体に入る文のみ\n"
        "- コードブロックのみを返す（説明文・``` は不要）\n"
    )
    try:
        import anthropic

        client = anthropic.Anthropic()
        message = client.messages.create(
            model=_MODEL,
            max_tokens=1500,
            messages=[{"role": "user", "content": prompt}],
        )
        raw = "".join(
            block.text for block in message.content if block.type == "text"
        ).strip()
        return _sanitize_orchestration(raw)
    except Exception:  # noqa: BLE001 - 失敗時はフォールバックさせる
        return None


def _sanitize_orchestration(raw: str) -> str | None:
    """LLM 出力を検証し、4 スペースインデントの本体に整える。

    マークダウンのコードフェンスを除去し、`result` 代入の存在と
    構文妥当性を確認する。不正なら None。
    """
    body = raw.strip()
    if body.startswith("```"):
        # ```python ... ``` を剥がす
        lines = body.splitlines()
        body = "\n".join(lines[1:-1]) if len(lines) >= 2 else ""
    body = textwrap.dedent(body).strip("\n")
    if not body or "result" not in body:
        return None
    # 関数本体として構文検証する
    try:
        ast.parse("async def _check(args):\n" + textwrap.indent(body, "    "))
    except SyntaxError:
        return None
    return textwrap.indent(body, "    ")
