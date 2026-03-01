# Semantic Organizer

ローカルで動作するAI画像仕分けアプリ。CLIPによる自然言語検索・スマートゴミ箱機能付き。

## 機能

| 機能 | 説明 |
|------|------|
| 📂 画像スキャン | JPG/PNG/WebP を再帰スキャン、Pillow で解像度、OpenCV で鮮明度取得 |
| 🧠 CLIP ベクトル化 | `clip-ViT-B-32` で 512 次元ベクトル生成、SQLite にキャッシュ |
| 🗑 スマートゴミ箱 | 短辺 < 256px / 50KB 未満 / CLIP 類似度スコアで候補抽出 → `.quarantine/` に移動 |
| 🔍 自然言語検索 | テキストをベクトル化しコサイン類似度で画像ランキング |
| 🖥 Flet GUI | ネイティブデスクトップ UI（サイドバー・グリッドビュー・ステータスバー） |

## セットアップ

```bash
# 1. 仮想環境作成
python -m venv .venv && source .venv/bin/activate

# 2. 依存関係インストール
pip install -r requirements.txt

### 起動方法

1.  プロジェクトフォルダ内の **`launch.command`** をダブルクリックするだけです。
    （またはターミナルで `source .venv/bin/activate` から `python3 main.py` を実行してください）
```

> **注意**: 初回起動時に CLIP モデル（~340MB）が自動ダウンロードされます。

## ディレクトリ構成

```
semantic_organizer/
├── main.py                  # エントリーポイント
├── requirements.txt
├── backend/
│   ├── scanner.py           # 画像スキャン・メタデータ抽出
│   ├── database.py          # SQLite キャッシュ
│   ├── vectorizer.py        # CLIP ベクトル化
│   ├── trash.py             # スマートゴミ箱ロジック
│   └── search.py            # 自然言語検索
├── ui/
│   ├── app.py               # アプリ本体（コントローラー）
│   ├── sidebar.py           # サイドバーUI
│   ├── main_area.py         # 検索・グリッドUI
│   └── statusbar.py         # ステータスバーUI
└── .quarantine/             # 隔離フォルダ（自動生成）
```

## 主な設定値

| パラメータ | デフォルト | 説明 |
|-----------|-----------|------|
| `MIN_SHORT_SIDE_PX` | 256 | ゴミ箱判定: 短辺の最小ピクセル数 |
| `MIN_FILE_SIZE_KB` | 50 | ゴミ箱判定: 最小ファイルサイズ |
| CLIP 閾値 (Trash) | 0.22 | サイドバーのスライダーで調整可能 |
| CLIP 閾値 (Search) | 0.25 | `search.py` の `DEFAULT_SIMILARITY_THRESHOLD` |
