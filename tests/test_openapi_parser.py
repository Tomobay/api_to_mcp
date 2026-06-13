"""openapi_parser のユニットテスト。"""

from __future__ import annotations

import pytest

from tools.openapi_parser import ParsedAPI, parse_spec, validate_spec


def test_parse_spec_extracts_metadata(petstore_spec: dict) -> None:
    parsed = parse_spec(petstore_spec)
    assert isinstance(parsed, ParsedAPI)
    assert parsed.title == "Petstore"
    assert parsed.version == "1.0.0"
    assert parsed.base_url == "https://api.example.com/v1"


def test_parse_spec_extracts_all_endpoints(petstore_spec: dict) -> None:
    parsed = parse_spec(petstore_spec)
    # GET /pets と POST /pets の 2 件
    assert len(parsed.endpoints) == 2
    keys = {(e.method, e.path) for e in parsed.endpoints}
    assert keys == {("GET", "/pets"), ("POST", "/pets")}


def test_parse_spec_keeps_operation_details(petstore_spec: dict) -> None:
    parsed = parse_spec(petstore_spec)
    get_pets = next(e for e in parsed.endpoints if e.method == "GET")
    assert get_pets.operation_id == "listPets"
    assert get_pets.summary == "ペット一覧を取得"
    assert get_pets.parameters[0]["name"] == "limit"


def test_parse_spec_resolves_refs(petstore_spec: dict) -> None:
    """$ref が展開され、生の {"$ref": ...} が残らないこと。"""
    parsed = parse_spec(petstore_spec)
    post_pets = next(e for e in parsed.endpoints if e.method == "POST")
    schema = post_pets.request_body["content"]["application/json"]["schema"]
    assert "$ref" not in schema
    assert schema["properties"]["name"]["type"] == "string"


def test_parse_spec_rejects_non_dict() -> None:
    with pytest.raises(ValueError, match="OpenAPI"):
        parse_spec(["not", "a", "spec"])  # type: ignore[arg-type]


def test_validate_spec_accepts_valid(petstore_spec: dict) -> None:
    # 例外を投げなければ OK
    validate_spec(petstore_spec)


def test_validate_spec_rejects_invalid() -> None:
    with pytest.raises(ValueError):
        validate_spec({"not": "openapi"})
