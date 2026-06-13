"""generate_skill / generate_mcp の統合テスト。"""

from __future__ import annotations

import ast

import pytest
import yaml

from tools.generate_mcp import build_tool_context, generate_mcp, render_server_code
from tools.generate_skill import build_skill_dict, generate_skill, sanitize_skill_name


@pytest.fixture
def skill_args() -> dict:
    return {
        "skill_name": "Pet Manager!",
        "purpose": "ペットの一覧取得と登録を行う",
        "selected_endpoints": [
            {
                "method": "GET",
                "path": "/pets",
                "operation_id": "listPets",
                "summary": "ペット一覧",
                "parameters": [
                    {"name": "limit", "in": "query", "required": False,
                     "schema": {"type": "integer"}}
                ],
                "request_body": None,
            },
            {
                "method": "POST",
                "path": "/pets/{petId}",
                "operation_id": "updatePet",
                "summary": "ペット更新",
                "parameters": [
                    {"name": "petId", "in": "path", "required": True,
                     "schema": {"type": "string"}}
                ],
                "request_body": {"required": True},
            },
        ],
        "inputs": "ペットの属性",
        "outputs": "登録結果",
        "error_handling": "APIエラーはそのまま返す",
        "base_url": "https://api.example.com/v1",
        "auth_type": "bearer",
        "auth_env_var": "PET_TOKEN",
    }


def test_sanitize_skill_name_strips_unsafe() -> None:
    assert sanitize_skill_name("Pet Manager!") == "pet-manager"
    assert sanitize_skill_name("../../etc") == "etc"


def test_sanitize_skill_name_rejects_empty() -> None:
    with pytest.raises(ValueError):
        sanitize_skill_name("!!!")


def test_build_skill_dict_structures_auth(skill_args: dict) -> None:
    skill = build_skill_dict(skill_args)
    assert skill["name"] == "pet-manager"
    assert skill["auth"] == {"type": "bearer", "env_var": "PET_TOKEN"}
    assert len(skill["endpoints"]) == 2


def test_build_tool_context_extracts_params() -> None:
    ctx = build_tool_context(
        {
            "method": "POST",
            "path": "/pets/{petId}",
            "operation_id": "updatePet",
            "summary": "更新",
            "parameters": [{"name": "petId", "in": "path", "required": True}],
            "request_body": {"required": True},
        }
    )
    assert ctx["name"] == "updatepet"
    assert ctx["path_params"] == ["petId"]
    assert ctx["has_body"] is True
    assert "petId" in ctx["input_schema"]["required"]
    assert "body" in ctx["input_schema"]["required"]


def test_render_server_code_is_valid_python(skill_args: dict) -> None:
    skill = build_skill_dict(skill_args)
    code = render_server_code(skill)
    # 生成コードが構文的に正しい Python であること
    ast.parse(code)
    assert 'BASE_URL = "https://api.example.com/v1"' in code
    assert "PET_TOKEN" in code
    assert "listpets" in code
    assert "updatepet" in code


def test_render_server_code_no_unused_imports_without_auth(skill_args: dict) -> None:
    """auth=none のとき os を import しない（unused import 回避）。"""
    args = {**skill_args, "auth_type": "none"}
    skill = build_skill_dict(args)
    code = render_server_code(skill)
    ast.parse(code)
    assert "import os" not in code
    assert "import json" not in code


def test_render_server_code_imports_os_with_auth(skill_args: dict) -> None:
    skill = build_skill_dict(skill_args)
    code = render_server_code(skill)
    assert "import os" in code


@pytest.mark.asyncio
async def test_generate_skill_writes_file(skill_args: dict, tmp_path, monkeypatch) -> None:
    import importlib

    gs = importlib.import_module("tools.generate_skill")

    monkeypatch.setattr(gs, "_SKILLS_DIR", tmp_path)
    msg = await generate_skill(skill_args)
    out = tmp_path / "pet-manager.yaml"
    assert out.is_file()
    assert "保存しました" in msg
    loaded = yaml.safe_load(out.read_text(encoding="utf-8"))
    assert loaded["name"] == "pet-manager"


@pytest.mark.asyncio
async def test_generate_mcp_end_to_end(skill_args: dict, tmp_path, monkeypatch) -> None:
    import importlib

    gm = importlib.import_module("tools.generate_mcp")

    skill = build_skill_dict(skill_args)
    skill_file = tmp_path / "pet-manager.yaml"
    skill_file.write_text(
        yaml.safe_dump(skill, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    # skills/ 配下チェックと出力先を tmp に向ける
    monkeypatch.setattr(gm, "_SKILLS_DIR", tmp_path)
    monkeypatch.setattr(gm, "_MCP_SERVERS_DIR", tmp_path / "out")

    msg = await generate_mcp(str(skill_file))
    out = tmp_path / "out" / "pet-manager.py"
    assert out.is_file()
    ast.parse(out.read_text(encoding="utf-8"))
    assert "claude_desktop_config.json" in msg


@pytest.mark.asyncio
async def test_generate_mcp_rejects_outside_skills(tmp_path, monkeypatch) -> None:
    import importlib

    gm = importlib.import_module("tools.generate_mcp")

    monkeypatch.setattr(gm, "_SKILLS_DIR", tmp_path / "skills")
    (tmp_path / "skills").mkdir()
    rogue = tmp_path / "rogue.yaml"
    rogue.write_text("name: x", encoding="utf-8")
    with pytest.raises(ValueError, match="skills/ 配下"):
        await generate_mcp(str(rogue))
