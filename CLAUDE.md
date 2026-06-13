# MCP Generator

## このプロジェクトについて
OpenAPI仕様を入力として、Skill定義（YAML）と
MCPサーバーコード（Python）を生成するMCPツール。

「MCPを生成するMCP」として動作する。

---

## アーキテクチャ

```
Claude Code
    ↓ 呼び出す
MCP Generator Server（server.py）
    ├── tool: analyze_openapi
    ├── tool: generate_skill  
    └── tool: generate_mcp
```

---

## ツールの責務

### analyze_openapi
- OpenAPI仕様のURLまたはファイルを受け取る
- エンドポイント一覧・メソッド・概要を整理して返す
- 入出力スキーマも含めて返す

### generate_skill
- analyze結果とヒアリング回答を受け取る
- Skill定義（YAML）を生成してskills/に保存する
- 保存パスを返す

### generate_mcp
- Skill定義（YAML）のパスを受け取る
- MCPサーバーコード（Python）を生成してmcp_servers/に保存する
- claude_desktop_config.jsonへの追記内容も返す

---

## ヒアリングフロー（Claude Codeが担当）

analyze_openapi実行後、以下の順番でユーザーに質問する。
前の回答を踏まえて質問を調整すること。

1. このAPIで実現したい業務を教えてください
2. 以下のエンドポイントから使いたいものはどれですか？（一覧を提示）
3. それらをどう組み合わせますか？
4. 入力として何を受け取りますか？
5. 出力として何を返しますか？
6. エラー時はどう振る舞いますか？

ヒアリング完了後にgenerate_skillを呼ぶ。
Skill定義をユーザーに確認してからgenerate_mcpを呼ぶ。

---

## ファイル構成

```
mcp-generator/
├── CLAUDE.md
├── server.py          # MCPサーバー本体
├── tools/
│   ├── __init__.py
│   ├── analyze.py     # OpenAPI解析
│   ├── generate_skill.py   # Skill定義生成
│   └── generate_mcp.py     # MCPコード生成
├── templates/
│   ├── skill.yaml.jinja     # Skill定義テンプレート
│   └── mcp_server.py.jinja  # MCPコードテンプレート
├── skills/            # 生成されたYAMLの保存先
├── mcp_servers/       # 生成されたMCPコードの保存先
├── pyproject.toml
└── .env.example
```

---

## 開発ルール

- 認証情報は必ず環境変数から読み込む
- .envはGitにコミットしない
- 1 Skill = 1セッションで完結する業務
- 生成コードにはコメントを含める
- エラーメッセージは日本語でよい

---

## セットアップ

```bash
uv sync
cp .env.example .env
# .envにANTHROPIC_API_KEYを設定
```

## Claude Desktopへの登録

```json
{
  "mcpServers": {
    "mcp-generator": {
      "command": "uv",
      "args": ["run", "server.py"],
      "cwd": "/path/to/mcp-generator"
    }
  }
}
```
