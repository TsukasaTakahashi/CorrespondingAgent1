# SumaiAgent - 不動産AIアプリケーション

不動産物件の管理と検索・相談機能を提供するAIアプリケーションです。

## 機能

### 管理者機能
- 物件ヒアリングシート（Word/テキストファイル）のアップロード
- 物件情報の自動解析・抽出
- 物件一覧の管理

### ユーザー機能
- 物件の選択・検索
- RAG機能による物件詳細情報の問い合わせ
- 対話型インターフェース

## 技術スタック

### バックエンド
- FastAPI
- Python 3.8+
- python-docx (Word文書読み込み)
- JSON永続化

### フロントエンド
- React 18
- ChatGPT風UIデザイン
- レスポンシブデザイン

## セットアップ

### 1. 依存関係のインストール

```bash
# Python仮想環境の作成・アクティベート
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# Python依存関係
pip install -r requirements.txt

# Node.js依存関係
npm install
```

### 2. サーバー起動

```bash
# バックエンド（別ターミナル）
source venv/bin/activate
uvicorn main:app --host 0.0.0.0 --port 8001 --reload

# フロントエンド（別ターミナル）
npm start
```

### 3. アクセス

- フロントエンド: http://localhost:3000
- バックエンドAPI: http://localhost:8001
- API文書: http://localhost:8001/docs

## 使用方法

1. **管理者モード**でヒアリングシートをアップロード
2. **ユーザーモード**で検索対象物件を選択
3. 物件について質問（「賃料は？」「築年数は？」など）
4. RAG機能により関連情報を抽出して回答

## 開発履歴

- 基本UIフレームワーク構築
- ChatGPT風デザイン適用
- Word文書読み込み機能
- 物件情報自動抽出
- データ永続化
- RAG機能実装