# MCP Generator

## 概要
OpenAPI仕様を読み込み、対話でSkill定義（YAML）と
MCPサーバーコード（Python）を生成するツール。

---

## 使い方
ユーザーがOpenAPI仕様のURLまたはファイルを提供したら、
以下のワークフローを順番に実行する。

---

## ワークフロー

### STEP 1: OpenAPI仕様の解析
- OpenAPI仕様を読み込む
- 利用可能なエンドポイントを一覧化する
- 各エンドポイントの操作・入出力を整理する
- ユーザーに概要を提示する

### STEP 2: ヒアリング
以下の質問を順番にユーザーに行う。
次の質問は前の回答を踏まえて行うこと。

Q1. このAPIで実現したい業務を教えてください
Q2. 以下のエンドポイント一覧から使いたいものはどれですか？
    （STEP1で整理した一覧を提示する）
Q3. それらをどう組み合わせますか？
    （例：検索して、なければ作成する）
Q4. 入力として何を受け取りますか？
Q5. 出力として何を返しますか？
Q6. エラー時はどう振る舞いますか？

### STEP 3: Skill定義（YAML）の生成
ヒアリング結果を元に以下のフォーマットで生成する。
生成後にユーザーに確認を取ること。

​```yaml
skill:
  name: [skill名]
  saas: [SaaS名]
  description: [業務の説明]
  trigger: [いつ使うか]
  
  inputs:
    - name: [入力名]
      type: [型]
      description: [説明]
      
  outputs:
    - name: [出力名]
      type: [型]
      description: [説明]

  steps:
    - [ステップ名]:
        method: [api | llm]
        endpoint: [使用するエンドポイント]
        action: [操作内容]
        
  error_handling:
    - [エラーケース]: [対処法]
    
  auth:
    type: api_key
    env: [環境変数名]
​```

### STEP 4: MCPコード（Python）の生成
Skill定義を元に以下の構成でPythonコードを生成する。

​```
mcp_servers/
└── [skill名].py
    - MCP SDKを使用
    - 環境変数から認証情報を読み込む
    - Skill定義のstepsを順番に実行
    - エラーハンドリングを実装
    - 入出力はSkill定義に従う
​```

### STEP 5: 動作確認
以下を提示する。
- .envの設定方法
- claude_desktop_config.jsonへの追記方法
- テスト用のプロンプト例

---

## ファイル構成
​```
mcp-generator/
├── CLAUDE.md
├── skills/
│   └── [skill名].yaml
├── mcp_servers/
│   └── [skill名].py
└── .env.example
​```

---

## 制約
- MCPコードはPythonで生成する
- 認証情報は必ず環境変数から読み込む
- .envはGitにコミットしない
- 1つのSkillは1セッションで完結する業務に限定する
