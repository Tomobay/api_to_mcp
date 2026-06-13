"""MCP Generator Server.

OpenAPI仕様を入力として、Skill定義（YAML）とMCPサーバーコード（Python）を
生成するMCPツール。Claude Codeから呼び出されることを想定している。
"""

from __future__ import annotations

import asyncio
from typing import Any

from dotenv import load_dotenv
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

from tools.analyze import analyze_openapi
from tools.generate_mcp import generate_mcp
from tools.generate_skill import generate_skill

load_dotenv()

app: Server = Server("mcp-generator")


@app.list_tools()
async def list_tools() -> list[Tool]:
    """3つのtoolをClaude Codeに公開する。"""
    return [
        Tool(
            name="analyze_openapi",
            description=(
                "OpenAPI仕様（URLまたはファイルパス）を解析し、エンドポイント一覧と"
                "入出力スキーマを整理して返す。Skill設計の起点として使う。"
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "source": {
                        "type": "string",
                        "description": "OpenAPI仕様のURLまたはローカルファイルパス",
                    },
                },
                "required": ["source"],
            },
        ),
        Tool(
            name="generate_skill",
            description=(
                "analyze_openapi結果とヒアリング回答からSkill定義（YAML）を生成し、"
                "skills/ディレクトリに保存する。保存パスを返す。"
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "skill_name": {
                        "type": "string",
                        "description": "Skill名（ファイル名にも使う、kebab-case推奨）",
                    },
                    "purpose": {
                        "type": "string",
                        "description": "このSkillで実現したい業務の説明",
                    },
                    "selected_endpoints": {
                        "type": "array",
                        "items": {"type": "object"},
                        "description": "analyze_openapiで抽出したエンドポイントのうち、使用するもの",
                    },
                    "inputs": {
                        "type": "string",
                        "description": "ユーザーから受け取る入力の説明",
                    },
                    "outputs": {
                        "type": "string",
                        "description": "ユーザーに返す出力の説明",
                    },
                    "error_handling": {
                        "type": "string",
                        "description": "エラー時の振る舞い方針",
                    },
                    "base_url": {
                        "type": "string",
                        "description": "API の base URL（analyze 結果の servers から。省略可）",
                    },
                    "auth_type": {
                        "type": "string",
                        "enum": ["none", "bearer", "api_key"],
                        "description": "認証方式（省略時 none）",
                    },
                    "auth_env_var": {
                        "type": "string",
                        "description": "認証トークンを読む環境変数名（例: API_TOKEN）",
                    },
                    "auth_header_name": {
                        "type": "string",
                        "description": "api_key 方式でのヘッダ名（例: X-API-Key）",
                    },
                    "mode": {
                        "type": "string",
                        "enum": ["per_endpoint", "bundled"],
                        "description": (
                            "生成方式。per_endpoint=1エンドポイント1tool（既定）、"
                            "bundled=複数を1業務toolに束ねる（オーケストレーションはLLM補完）"
                        ),
                    },
                },
                "required": [
                    "skill_name",
                    "purpose",
                    "selected_endpoints",
                    "inputs",
                    "outputs",
                    "error_handling",
                ],
            },
        ),
        Tool(
            name="generate_mcp",
            description=(
                "Skill定義（YAML）を読み込み、対応するMCPサーバーコード（Python）を生成し、"
                "mcp_servers/ディレクトリに保存する。claude_desktop_config.jsonへの追記内容も返す。"
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "skill_path": {
                        "type": "string",
                        "description": "generate_skillで保存されたYAMLファイルのパス",
                    },
                },
                "required": ["skill_path"],
            },
        ),
    ]


@app.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    """tool呼び出しを各実装にディスパッチする。

    例外は握りつぶさず、日本語のエラーメッセージとして返す（MCPクライアントが
    内容を読めるようにするため。プロトコルレベルでの異常終了を避ける）。
    """
    try:
        if name == "analyze_openapi":
            result = await analyze_openapi(arguments["source"])
        elif name == "generate_skill":
            result = await generate_skill(arguments)
        elif name == "generate_mcp":
            result = await generate_mcp(arguments["skill_path"])
        else:
            raise ValueError(f"未知のtool: {name}")
    except ValueError as exc:
        # 想定内のバリデーション・入力エラー
        return [TextContent(type="text", text=f"エラー: {exc}")]
    except Exception as exc:  # noqa: BLE001 - クライアントに原因を返すため一括捕捉
        return [TextContent(type="text", text=f"予期しないエラー: {exc}")]

    return [TextContent(type="text", text=result)]


async def _run() -> None:
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
