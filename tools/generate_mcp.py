"""generate_mcp tool.

Skill 定義（YAML）から MCP サーバーコード（Python）を生成し、
mcp_servers/ に保存する。claude_desktop_config.json への追記内容も返す。
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path
from typing import Any

import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape

from tools import llm

_ROOT = Path(__file__).resolve().parent.parent
_TEMPLATES_DIR = _ROOT / "templates"
_SKILLS_DIR = _ROOT / "skills"
_MCP_SERVERS_DIR = _ROOT / "mcp_servers"
_TOOL_NAME_RE = re.compile(r"[^a-zA-Z0-9_]+")
# 生成モード
_MODE_PER_ENDPOINT = "per_endpoint"
_MODE_BUNDLED = "bundled"


def _validate_skill_path(skill_path: str) -> Path:
    """skill_path が skills/ 配下にあることを検証する（パストラバーサル対策）。"""
    path = Path(skill_path).resolve()
    if not path.is_file():
        raise ValueError(f"Skill定義ファイルが見つかりません: {skill_path}")
    if _SKILLS_DIR.resolve() not in path.parents:
        raise ValueError(
            f"Skill定義は skills/ 配下に存在する必要があります: {skill_path}"
        )
    return path


def _tool_name(endpoint: dict[str, Any]) -> str:
    """エンドポイントから安全な tool 名を決める（operation_id 優先）。"""
    base = endpoint.get("operation_id") or (
        f"{endpoint['method']}_{endpoint['path']}"
    )
    return _TOOL_NAME_RE.sub("_", base).strip("_").lower()


def _path_param_names(path: str) -> list[str]:
    """パステンプレート中の {name} を抽出する。"""
    return re.findall(r"\{([^}]+)\}", path)


def build_tool_context(endpoint: dict[str, Any]) -> dict[str, Any]:
    """1 エンドポイントからテンプレート用の tool コンテキストを構築する。"""
    path = endpoint["path"]
    path_params = _path_param_names(path)
    query_params = [
        p["name"]
        for p in endpoint.get("parameters", [])
        if p.get("in") == "query" and p.get("name")
    ]
    has_body = endpoint.get("request_body") is not None

    properties: dict[str, Any] = {}
    required: list[str] = []
    for name in path_params:
        properties[name] = {"type": "string", "description": f"パスパラメータ {name}"}
        required.append(name)
    for p in endpoint.get("parameters", []):
        if p.get("in") == "query" and p.get("name"):
            properties[p["name"]] = p.get("schema", {"type": "string"})
            if p.get("required"):
                required.append(p["name"])
    if has_body:
        properties["body"] = {"type": "object", "description": "リクエストボディ"}
        required.append("body")

    input_schema: dict[str, Any] = {"type": "object", "properties": properties}
    if required:
        input_schema["required"] = required

    return {
        "name": _tool_name(endpoint),
        "description": endpoint.get("summary") or f"{endpoint['method']} {path}",
        "method": endpoint["method"],
        "path": path,
        "path_params": path_params,
        "query_params": query_params,
        "has_body": has_body,
        "input_schema": input_schema,
    }


def _make_env() -> Environment:
    """Jinja 環境を生成する（コード生成用に autoescape は無効）。"""
    env = Environment(
        loader=FileSystemLoader(str(_TEMPLATES_DIR)),
        autoescape=select_autoescape(enabled_extensions=()),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["tojson"] = lambda v: json.dumps(v, ensure_ascii=False)
    return env


def _auth_kwargs(skill: dict[str, Any]) -> dict[str, str]:
    """テンプレート用の認証関連コンテキストを返す。"""
    auth = skill.get("auth", {}) or {}
    return {
        "auth_type": auth.get("type", "none"),
        "auth_env_var": auth.get("env_var", "API_TOKEN"),
        "auth_header_name": auth.get("header_name", "X-API-Key"),
    }


def merge_input_schema(tools: list[dict[str, Any]]) -> dict[str, Any]:
    """複数ツールの入力スキーマを 1 つに統合する（bundled 用）。

    プロパティは和集合。required は緩めるため空にする
    （オーケストレーションが一部のみ使う場合があるため）。
    """
    properties: dict[str, Any] = {}
    for t in tools:
        properties.update(t["input_schema"].get("properties", {}))
    return {"type": "object", "properties": properties}


def render_server_code(skill: dict[str, Any]) -> str:
    """Skill dict から per_endpoint モードの MCP サーバーコードを生成する。"""
    template = _make_env().get_template("mcp_server.py.jinja")
    tools = [build_tool_context(ep) for ep in skill.get("endpoints", [])]
    return template.render(
        skill_name=skill["name"],
        description=skill.get("description", ""),
        base_url=skill.get("base_url", ""),
        tools=tools,
        **_auth_kwargs(skill),
    )


def render_bundled_code(skill: dict[str, Any]) -> tuple[str, bool]:
    """bundled モードのコードを生成する。

    オーケストレーションは LLM が有効なら生成し、構文不正・無効時は
    決定論的な順次呼び出しにフォールバックする。出力は常に妥当な Python。

    Returns:
        (生成コード, LLM オーケストレーションを採用したか)。
    """
    template = _make_env().get_template("mcp_server_bundled.py.jinja")
    tools = [build_tool_context(ep) for ep in skill.get("endpoints", [])]
    tool_name = _TOOL_NAME_RE.sub("_", skill["name"]).strip("_").lower()
    input_schema = merge_input_schema(tools)

    def _render(orchestration_body: str | None, used_llm: bool) -> str:
        return template.render(
            skill_name=skill["name"],
            description=skill.get("description", ""),
            base_url=skill.get("base_url", ""),
            tool_name=tool_name,
            input_schema=input_schema,
            tools=tools,
            orchestration_body=orchestration_body,
            used_llm=used_llm,
            **_auth_kwargs(skill),
        )

    orchestration_body = llm.generate_orchestration(skill, tools)
    if orchestration_body is not None:
        code = _render(orchestration_body, used_llm=True)
        try:
            ast.parse(code)
            return code, True
        except SyntaxError:
            pass  # フォールバックへ
    return _render(None, used_llm=False), False


def _config_snippet(skill_name: str, server_path: Path) -> str:
    """claude_desktop_config.json への追記スニペットを生成する。"""
    config = {
        "mcpServers": {
            skill_name: {
                "command": "uv",
                "args": ["run", str(server_path)],
                "cwd": str(_ROOT),
            }
        }
    }
    return json.dumps(config, ensure_ascii=False, indent=2)


async def generate_mcp(skill_path: str) -> str:
    """Skill 定義から MCP サーバーコードを生成する。

    Args:
        skill_path: generate_skill が保存した YAML のパス。

    Returns:
        保存先パスと claude_desktop_config.json への追記内容。
    """
    path = _validate_skill_path(skill_path)
    skill = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(skill, dict) or "name" not in skill:
        raise ValueError("Skill定義の形式が不正です（name が必要）")

    mode = skill.get("mode", _MODE_PER_ENDPOINT)
    if mode == _MODE_BUNDLED:
        code, used_llm = render_bundled_code(skill)
        mode_note = (
            "bundled モード（LLM 生成オーケストレーション）"
            if used_llm
            else "bundled モード（既定の順次呼び出し。LLM 無効のため）"
        )
    else:
        code = render_server_code(skill)
        mode_note = "per_endpoint モード（1 エンドポイント = 1 tool）"

    _MCP_SERVERS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = _MCP_SERVERS_DIR / f"{skill['name']}.py"
    out_path.write_text(code, encoding="utf-8")

    snippet = _config_snippet(skill["name"], out_path)
    return (
        f"MCPサーバーコードを生成しました: {out_path}\n"
        f"生成方式: {mode_note}\n\n"
        f"claude_desktop_config.json に以下を追記してください:\n\n"
        f"```json\n{snippet}\n```"
    )
