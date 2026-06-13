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

import os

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
