# MCP Generator

OpenAPI 仕様を入力として、**Skill 定義（YAML）** と **MCP サーバーコード（Python）** を生成する MCP ツールです。「MCP を生成する MCP」として動作します。

Claude Code / Claude Desktop から呼び出し、対話的なヒアリングを通じて、任意の REST API を Claude が使える MCP サーバーへ変換します。

---

## 仕組み

```
Claude Code / Desktop
      │ 呼び出す
      ▼
MCP Generator Server (server.py)
      ├─ analyze_openapi   … OpenAPI を解析しエンドポイント一覧を返す
      ├─ generate_skill    … ヒアリング結果から Skill 定義(YAML)を生成
      └─ generate_mcp      … Skill 定義から MCP サーバーコード(Python)を生成
```

生成は **デフォルト決定論的（テンプレート展開）**で、LLM はオプションのハイブリッド構成です。`ANTHROPIC_API_KEY` が無くても全機能が動作します（[LLM 補完](#llm-補完ハイブリッド) 参照）。

---

## セットアップ

[uv](https://docs.astral.sh/uv/) が必要です。

```bash
uv sync
cp .env.example .env
# 必要に応じて .env を編集（LLM 補完を使う場合のみ ANTHROPIC_API_KEY を設定）
```

### Claude Desktop への登録

`claude_desktop_config.json` に追記します。

```json
{
  "mcpServers": {
    "mcp-generator": {
      "command": "uv",
      "args": ["run", "server.py"],
      "cwd": "/path/to/api_to_mcp"
    }
  }
}
```

---

## 使い方（ワークフロー）

OpenAPI 仕様の URL またはファイルを Claude に渡すところから始めます。Claude が以下の流れを案内します。

### 1. 解析（analyze_openapi）

OpenAPI 仕様を解析し、エンドポイント一覧・パラメータ・入出力スキーマを返します。`$ref` は解決済みです。

```
入力: OpenAPI 仕様の URL またはローカルファイルパス
出力: エンドポイント一覧（Markdown）+ 機械可読 JSON
```

### 2. ヒアリング

解析結果をもとに、Claude が以下を順に質問します（前の回答を踏まえて調整）。

1. このAPI で実現したい業務は？
2. 使いたいエンドポイントはどれ？
3. それらをどう組み合わせる？
4. 入力として何を受け取る？
5. 出力として何を返す？
6. エラー時はどう振る舞う？

### 3. Skill 定義の生成（generate_skill）

ヒアリング回答から Skill 定義（YAML）を `skills/` に保存します。1 Skill = 1 セッションで完結する業務が単位です。

主なフィールド:

| フィールド | 説明 |
|---|---|
| `name` | Skill 名（kebab-case にサニタイズ） |
| `description` | 業務の説明 |
| `base_url` | API の base URL |
| `auth` | 認証方式（`none` / `bearer` / `api_key`）と環境変数名 |
| `mode` | 生成方式（`per_endpoint` / `bundled`、下記参照） |
| `endpoints` | 使用するエンドポイント一覧 |

保存後、内容を確認してから次へ進みます。

### 4. MCP コードの生成（generate_mcp）

Skill 定義（YAML）から MCP サーバーコードを `mcp_servers/` に生成し、`claude_desktop_config.json` への追記スニペットを返します。生成されたサーバーを登録すれば、Claude から対象 API を呼び出せます。

---

## 生成モード

`mode` フィールドで 2 通りの生成方式を選べます。

### `per_endpoint`（既定）

**1 エンドポイント = 1 tool**。選択した各エンドポイントが独立した MCP tool になります。決定論的で確実です。単純な API ラッパーに向きます。

### `bundled`

**複数エンドポイント = 1 業務 tool**。検索→注文のような一連の業務フローを、1 つの tool に束ねます。

- オーケストレーション（呼び出し順・条件分岐）は **LLM 補完が有効なときに生成**されます。
- LLM が無効、または生成コードが構文的に不正な場合は、**各エンドポイントを順次呼び出す決定論的なフォールバック**になります（出力は常に妥当な Python）。
- 生成コードには各エンドポイントを呼ぶ `_call_*` ヘルパーが含まれるため、手動で業務ロジックを編集することもできます。

---

## LLM 補完（ハイブリッド）

生成は既定で決定論的です。以下を **両方**満たすときのみ、LLM（Anthropic API）による補完が有効になります。

- 環境変数 `MCP_GENERATOR_USE_LLM` が `1` / `true` / `yes`
- `ANTHROPIC_API_KEY` が設定済み

LLM が担当するのは次の部分です。いずれも失敗時は安全にフォールバックします。

| 箇所 | 補完内容 | フォールバック |
|---|---|---|
| generate_skill | `description` の自然言語ブラッシュアップ | 入力された `purpose` をそのまま使用 |
| generate_mcp (bundled) | オーケストレーション本体の生成 | 順次呼び出しの既定実装 |

---

## 認証

生成された MCP サーバーは、認証情報を **環境変数から読み込みます**（コードにハードコードしません）。

| `auth.type` | 動作 |
|---|---|
| `none` | 認証なし |
| `bearer` | `Authorization: Bearer <env_var の値>` |
| `api_key` | 指定ヘッダ名に `<env_var の値>` を付与 |

---

## ディレクトリ構成

```
api_to_mcp/
├── server.py                 # MCP サーバー本体（3 tool を公開）
├── tools/
│   ├── analyze.py            # OpenAPI 解析（URL/ファイル → テキスト）
│   ├── openapi_parser.py     # 解析の純関数ロジック（$ref 解決・検証）
│   ├── generate_skill.py     # Skill 定義(YAML)生成
│   ├── generate_mcp.py       # MCP コード生成（per_endpoint / bundled）
│   └── llm.py                # オプションの LLM 補完（no-op フォールバック）
├── templates/
│   ├── mcp_server.py.jinja          # per_endpoint 用テンプレート
│   └── mcp_server_bundled.py.jinja  # bundled 用テンプレート
├── skills/                   # 生成された Skill 定義の保存先
├── mcp_servers/              # 生成された MCP コードの保存先
├── tests/                    # pytest
└── pyproject.toml
```

---

## 開発

```bash
uv run pytest -q                          # テスト
uv run ruff check .                       # lint
uv run bandit -c pyproject.toml -r tools server.py   # セキュリティ静的解析
```

CI（GitHub Actions）が PR ごとに ruff・bandit・pytest を Python 3.11 / 3.12 で実行します。

### 開発ルール

- 認証情報は必ず環境変数から読み込む（`.env` はコミットしない）
- 実装前にテストを追加・更新する（TDD）
- 1 コミット = 1 つの意味のある変更
- 生成コードにはコメントを含める
