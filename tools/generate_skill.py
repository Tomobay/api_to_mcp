"""generate_skill tool.

ヒアリング回答から Skill 定義（YAML）を構築し、skills/ に保存する。
生成はデフォルト決定論的（dict→YAML）。purpose の説明文のみ、
LLM 補完が有効なときにブラッシュアップする（ハイブリッド）。
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from tools import llm

# 保存先（プロジェクトルート基準）
_SKILLS_DIR = Path(__file__).resolve().parent.parent / "skills"
# skill_name に許可する文字（kebab-case）
_NAME_RE = re.compile(r"[^a-z0-9-]+")


def sanitize_skill_name(name: str) -> str:
    """skill_name を安全な kebab-case ファイル名に正規化する。

    パストラバーサル（/ や ..）を防ぐため英数とハイフンのみ残す。

    Raises:
        ValueError: 正規化後に空文字となる場合。
    """
    slug = _NAME_RE.sub("-", name.strip().lower()).strip("-")
    if not slug:
        raise ValueError("skill_name から有効なファイル名を生成できませんでした")
    return slug


def build_skill_dict(arguments: dict[str, Any]) -> dict[str, Any]:
    """ヒアリング回答から Skill 定義 dict を構築する（純関数）。"""
    auth_type = arguments.get("auth_type", "none")
    auth: dict[str, Any] = {"type": auth_type}
    if auth_type != "none":
        auth["env_var"] = arguments.get("auth_env_var", "API_TOKEN")
    if auth_type == "api_key":
        auth["header_name"] = arguments.get("auth_header_name", "X-API-Key")

    description = llm.refine_description(
        arguments["purpose"], fallback=arguments["purpose"]
    )

    # 生成モード（既定: 1 エンドポイント = 1 tool）
    mode = arguments.get("mode", "per_endpoint")
    if mode not in ("per_endpoint", "bundled"):
        raise ValueError(f"mode は per_endpoint / bundled のいずれかです: {mode!r}")

    return {
        "name": sanitize_skill_name(arguments["skill_name"]),
        "description": description,
        "base_url": arguments.get("base_url", ""),
        "auth": auth,
        "mode": mode,
        "inputs": arguments["inputs"],
        "outputs": arguments["outputs"],
        "error_handling": arguments["error_handling"],
        "endpoints": list(arguments["selected_endpoints"]),
    }


async def generate_skill(arguments: dict[str, Any]) -> str:
    """Skill 定義 YAML を生成・保存する。

    Args:
        arguments: skill_name / purpose / selected_endpoints / inputs /
            outputs / error_handling と、任意で base_url / auth_* 。

    Returns:
        保存先パスと生成 YAML を含む確認メッセージ。
    """
    skill = build_skill_dict(arguments)
    _SKILLS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = _SKILLS_DIR / f"{skill['name']}.yaml"
    content = yaml.safe_dump(skill, allow_unicode=True, sort_keys=False)
    out_path.write_text(content, encoding="utf-8")

    return (
        f"Skill定義を保存しました: {out_path}\n\n"
        f"内容を確認し、問題なければ generate_mcp に skill_path として渡してください。\n\n"
        f"```yaml\n{content}```"
    )
