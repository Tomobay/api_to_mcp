"""bundled モード（複数エンドポイント = 1 tool）のテスト。"""

from __future__ import annotations

import ast

import pytest
import yaml

from tools import llm
from tools.generate_mcp import (
    build_tool_context,
    generate_mcp,
    merge_input_schema,
    render_bundled_code,
)
from tools.generate_skill import build_skill_dict


@pytest.fixture
def bundled_args() -> dict:
    return {
        "skill_name": "order-flow",
        "purpose": "ペットを検索して注文する一連の業務",
        "selected_endpoints": [
            {
                "method": "GET",
                "path": "/pets",
                "operation_id": "listPets",
                "summary": "ペット検索",
                "parameters": [
                    {"name": "q", "in": "query", "schema": {"type": "string"}}
                ],
                "request_body": None,
            },
            {
                "method": "POST",
                "path": "/orders",
                "operation_id": "createOrder",
                "summary": "注文作成",
                "parameters": [],
                "request_body": {"required": True},
            },
        ],
        "inputs": "検索キーワード",
        "outputs": "注文結果",
        "error_handling": "失敗時はエラー文字列",
        "base_url": "https://api.example.com/v1",
        "auth_type": "bearer",
        "auth_env_var": "API_TOKEN",
        "mode": "bundled",
    }


def test_build_skill_dict_stores_mode(bundled_args: dict) -> None:
    skill = build_skill_dict(bundled_args)
    assert skill["mode"] == "bundled"


def test_build_skill_dict_rejects_invalid_mode(bundled_args: dict) -> None:
    with pytest.raises(ValueError, match="mode"):
        build_skill_dict({**bundled_args, "mode": "invalid"})


def test_merge_input_schema_unions_properties(bundled_args: dict) -> None:
    skill = build_skill_dict(bundled_args)
    tools = [build_tool_context(ep) for ep in skill["endpoints"]]
    merged = merge_input_schema(tools)
    # q（query）と body（POST）が統合される
    assert "q" in merged["properties"]
    assert "body" in merged["properties"]
    # bundled は required を緩める
    assert "required" not in merged


def test_render_bundled_fallback_is_valid_python(bundled_args: dict, monkeypatch) -> None:
    # LLM 無効（既定）→ 決定論的フォールバック
    monkeypatch.delenv("MCP_GENERATOR_USE_LLM", raising=False)
    skill = build_skill_dict(bundled_args)
    code, used_llm = render_bundled_code(skill)
    ast.parse(code)
    assert used_llm is False
    # 単一 tool 名・ヘルパー・順次呼び出しが含まれる
    assert '_TOOL_NAME = "order_flow"' in code
    assert "async def _call_listpets" in code
    assert "async def _call_createorder" in code
    assert 'results["listpets"]' in code


def test_render_bundled_uses_llm_body_when_valid(bundled_args: dict, monkeypatch) -> None:
    # LLM が妥当な本体を返すケースをモック
    def fake_orchestration(skill, tools):
        return "    pets = await _call_listpets(args)\n    result = pets"

    monkeypatch.setattr(llm, "generate_orchestration", fake_orchestration)
    skill = build_skill_dict(bundled_args)
    code, used_llm = render_bundled_code(skill)
    ast.parse(code)
    assert used_llm is True
    assert "pets = await _call_listpets(args)" in code
    # フォールバックの順次呼び出しは含まれない
    assert 'results["createorder"]' not in code


def test_render_bundled_falls_back_on_invalid_llm(bundled_args: dict, monkeypatch) -> None:
    # generate_orchestration が None（無効/構文不正扱い）を返す
    monkeypatch.setattr(llm, "generate_orchestration", lambda skill, tools: None)
    skill = build_skill_dict(bundled_args)
    code, used_llm = render_bundled_code(skill)
    ast.parse(code)
    assert used_llm is False


def test_sanitize_orchestration_rejects_invalid_syntax() -> None:
    assert llm._sanitize_orchestration("result = (unclosed") is None


def test_sanitize_orchestration_requires_result() -> None:
    assert llm._sanitize_orchestration("x = 1") is None


def test_sanitize_orchestration_strips_fences() -> None:
    raw = "```python\nresult = await _call_listpets(args)\n```"
    body = llm._sanitize_orchestration(raw)
    assert body is not None
    assert body.startswith("    ")  # 4 スペースインデント
    assert "result = await _call_listpets(args)" in body


@pytest.mark.asyncio
async def test_generate_mcp_bundled_end_to_end(bundled_args: dict, tmp_path, monkeypatch) -> None:
    import importlib

    gm = importlib.import_module("tools.generate_mcp")
    monkeypatch.delenv("MCP_GENERATOR_USE_LLM", raising=False)
    skill = build_skill_dict(bundled_args)
    skill_file = tmp_path / "order-flow.yaml"
    skill_file.write_text(
        yaml.safe_dump(skill, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    monkeypatch.setattr(gm, "_SKILLS_DIR", tmp_path)
    monkeypatch.setattr(gm, "_MCP_SERVERS_DIR", tmp_path / "out")

    msg = await generate_mcp(str(skill_file))
    out = tmp_path / "out" / "order-flow.py"
    assert out.is_file()
    ast.parse(out.read_text(encoding="utf-8"))
    assert "bundled モード" in msg
