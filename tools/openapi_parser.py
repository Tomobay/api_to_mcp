"""OpenAPI 仕様のパースロジック（純関数）。

IO（URL 取得・ファイル読み込み）からは分離し、テスト容易性を確保する。
analyze_openapi はこのモジュールを呼び出す薄いラッパーとして実装する。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import jsonref
from openapi_spec_validator import validate as _validate_openapi
from openapi_spec_validator.validation.exceptions import OpenAPIValidationError

# OpenAPI で定義されうる HTTP メソッド
_HTTP_METHODS = ("get", "post", "put", "patch", "delete", "head", "options", "trace")


@dataclass(frozen=True)
class Endpoint:
    """1 つの API オペレーションを表す不変オブジェクト。"""

    method: str
    path: str
    operation_id: str | None
    summary: str
    description: str
    parameters: list[dict[str, Any]]
    request_body: dict[str, Any] | None
    responses: dict[str, Any]


@dataclass(frozen=True)
class ParsedAPI:
    """解析済み OpenAPI 仕様の不変サマリ。"""

    title: str
    version: str
    base_url: str | None
    endpoints: tuple[Endpoint, ...]


def validate_spec(spec: dict[str, Any]) -> None:
    """OpenAPI 仕様としての妥当性を検証する。

    Raises:
        ValueError: 仕様が不正な場合（メッセージは日本語）。
    """
    try:
        _validate_openapi(spec)
    except OpenAPIValidationError as exc:
        raise ValueError(f"OpenAPI 仕様の検証に失敗しました: {exc.message}") from exc
    except Exception as exc:  # noqa: BLE001 - ライブラリの多様な例外を一括変換
        raise ValueError(f"OpenAPI 仕様を解釈できませんでした: {exc}") from exc


def parse_spec(spec: dict[str, Any]) -> ParsedAPI:
    """OpenAPI 仕様 dict を ParsedAPI に変換する。

    $ref は jsonref で解決してから抽出する。

    Args:
        spec: OpenAPI 仕様（JSON/YAML をロードした dict）。

    Returns:
        メタデータとエンドポイント一覧を含む ParsedAPI。

    Raises:
        ValueError: spec が dict でない場合。
    """
    if not isinstance(spec, dict):
        raise ValueError("OpenAPI 仕様は object（dict）である必要があります")

    # $ref を解決（循環参照は jsonref が遅延プロキシで扱う）
    resolved = jsonref.replace_refs(spec, proxies=False)

    info = resolved.get("info", {})
    title = info.get("title", "Untitled API")
    version = info.get("version", "0.0.0")
    base_url = _extract_base_url(resolved)

    endpoints = _extract_endpoints(resolved.get("paths", {}))
    return ParsedAPI(
        title=title,
        version=version,
        base_url=base_url,
        endpoints=tuple(endpoints),
    )


def _extract_base_url(resolved: dict[str, Any]) -> str | None:
    """servers[0].url を base_url として取り出す（なければ None）。"""
    servers = resolved.get("servers")
    if isinstance(servers, list) and servers:
        url = servers[0].get("url")
        if isinstance(url, str):
            return url
    return None


def _extract_endpoints(paths: dict[str, Any]) -> list[Endpoint]:
    """paths オブジェクトからエンドポイント一覧を構築する。"""
    endpoints: list[Endpoint] = []
    for path, path_item in paths.items():
        if not isinstance(path_item, dict):
            continue
        # パスレベル共通パラメータ
        common_params = path_item.get("parameters", [])
        for method in _HTTP_METHODS:
            operation = path_item.get(method)
            if not isinstance(operation, dict):
                continue
            endpoints.append(
                _build_endpoint(method, path, operation, common_params)
            )
    return endpoints


def _build_endpoint(
    method: str,
    path: str,
    operation: dict[str, Any],
    common_params: list[Any],
) -> Endpoint:
    """単一オペレーションから Endpoint を構築する。"""
    op_params = operation.get("parameters", [])
    merged_params = [*common_params, *op_params]
    return Endpoint(
        method=method.upper(),
        path=path,
        operation_id=operation.get("operationId"),
        summary=operation.get("summary", ""),
        description=operation.get("description", ""),
        parameters=merged_params,
        request_body=operation.get("requestBody"),
        responses=operation.get("responses", {}),
    )
