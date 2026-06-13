"""analyze_openapi の整形・ロードのテスト。"""

from __future__ import annotations

import json

import pytest

from tools.analyze import _parse_text, analyze_openapi, format_analysis
from tools.openapi_parser import parse_spec


def test_format_analysis_contains_endpoints(petstore_spec: dict) -> None:
    parsed = parse_spec(petstore_spec)
    text = format_analysis(parsed)
    assert "Petstore" in text
    assert "GET /pets" in text
    assert "POST /pets" in text


def test_format_analysis_embeds_machine_json(petstore_spec: dict) -> None:
    parsed = parse_spec(petstore_spec)
    text = format_analysis(parsed)
    block = text.split("```json")[1].split("```")[0]
    data = json.loads(block)
    assert len(data) == 2
    assert {d["method"] for d in data} == {"GET", "POST"}


def test_parse_text_rejects_scalar() -> None:
    with pytest.raises(ValueError, match="object"):
        _parse_text("just a string")


@pytest.mark.asyncio
async def test_analyze_openapi_from_file(tmp_path, petstore_spec: dict) -> None:
    spec_file = tmp_path / "spec.json"
    spec_file.write_text(json.dumps(petstore_spec), encoding="utf-8")
    text = await analyze_openapi(str(spec_file))
    assert "Petstore" in text
    assert "listPets" in text


@pytest.mark.asyncio
async def test_analyze_openapi_missing_file() -> None:
    with pytest.raises(ValueError, match="見つかりません"):
        await analyze_openapi("/no/such/file.json")
