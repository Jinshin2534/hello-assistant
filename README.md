# ハローアシスタント

「ハロー、アシスタント」と呼ぶと、声で答えてくれる自分専用の AI（Mac 用）。

- 耳: Mac のマイク → silero-vad で発話を切り出し → Whisper large-v3-turbo（mlx、Mac 内で処理）
- 頭: ログイン済みの Claude Code（`claude -p`、API キー不要）。会話はつながっていて、必要なら Web 検索もする
- 声: Hugging Face の Qwen3-TTS（0.6B CustomVoice、mlx-audio で Mac 内で合成）の用意された声 serena。文ができた順に読むので、返事の頭が早く出る（短い文で約1.5秒）
- 詳しい調べもの: 「〜を詳しく調べて」「リサーチして」と言うと、賢いほうのモデル（sonnet）が何回か検索して、要点を声で言い、詳しいまとめ（表・出典つき）を `data/research/` に Markdown で保存する（1〜3分）
- ファイルの変更: 作業フォルダ（既定 `~/ranzo_project`）の中のファイルを読んで答えたり、変えたりできる。変える前に必ず「〇〇を△△に変えるね、いい？」と聞き、「いいよ」で初めて書き込める（「だめ」「やめて」で取りやめ）。書き込みは作業フォルダの中だけに仕組みで制限してあり、コマンドは `ls` と `git status/diff` だけ
- 記憶: 「覚えといて」と言ったことは `data/memory.md` に残り、次から前提にする（手で書き換えてもよい）

## 使い方

```sh
(cd tts_qwen && uv sync)   # 初回だけ: 声の環境（Python 3.12）を作る
./assistant.sh          # マイクで話す
./assistant.sh --text   # 文字で試す
```

- 「ハロー、アシスタント、〜」で質問。「ハロー、アシスタント」だけなら「うん、なに？」と待ってくれる
- 返事のあと10秒は、呼びかけなしで続けて話せる
- ヘッドホンで聞いているときは、しゃべっている途中で話しかけると止まる。「ストップ」でも止まる
- 「またね」「おやすみ」で会話を閉じる

最初の起動でモデル（約2GB）をダウンロードする。初回はターミナルにマイクの許可を出す。

## ヘッドホンをつないだら自動で起動

```sh
./autostart.sh install    # ログイン時に見張り役を常駐させる（すぐ動き始める）
./autostart.sh status     # 様子を見る
./autostart.sh uninstall  # 外す
```

見張り役（`assistant/watch.py`、launchd）が3秒ごとに Bluetooth の接続を見て、WH-1000XM6 がつながったらアシスタントを起動し、外れたら止める。準備ができると「ポン」と鳴る。記録は `data/watch.log` と `data/assistant.log`。ヘッドホンの名前は `ASSISTANT_HEADPHONES` で変えられる（`./autostart.sh install` し直す）。

## 設定（環境変数）

| 変数 | 既定 | 意味 |
|---|---|---|
| `ASSISTANT_MIC` | `mac` | `mac` = MacBook のマイク / `headphones` = ヘッドホンのマイク / 機器名の一部 |
| `ASSISTANT_MODEL` | `haiku` | `sonnet` にすると賢くなるが少し遅い |
| `ASSISTANT_RESEARCH_MODEL` | `sonnet` | 「詳しく調べて」のときのモデル |
| `ASSISTANT_WORKSPACE` | `~/ranzo_project` | 読んだり変えたりしてよいフォルダ |
| `ASSISTANT_SPEED` | `1.0`（sbv2 は `1.25`） | 話す速さ（大きいほど速い。qwen は高さを変えずに伸び縮みさせる） |
| `ASSISTANT_TTS` | `qwen` | `sbv2` にすると前の Style-Bert-VITS2 の声 |
| `ASSISTANT_QWEN_VOICE` | `serena` | Qwen3 の用意された声（`vivian` `ono_anna` など）。空にすると下の手本の声をまねる |
| `ASSISTANT_QWEN_REF` / `ASSISTANT_QWEN_REF_TEXT` | `assets/voice_ref.wav` | まねる声の手本と、その中で言っている文。数秒の wav なら何でもよい |
| `ASSISTANT_STYLE` | `Neutral` | sbv2 のとき: `Happy` `Sad` `Angry` など |
| `ASSISTANT_VOICE_DIR` / `ASSISTANT_VOICE_FILE` | `jvnv-F1-jp` | sbv2 のとき: `jvnv-F2-jp` など別の声。`ASSISTANT_VOICE_REPO` で別の Style-Bert-VITS2 モデルも使える |

ヘッドホンのマイクを使うと、Bluetooth が通話用の方式に切り替わって音質が落ちる。なので既定では Mac のマイクで聞き、ヘッドホンには声だけを流す。

Qwen3-TTS は Apache-2.0。JVNV の声モデルは CC BY-SA 4.0。

```sh
uv run pytest   # 呼びかけ判定・文の区切り・読み上げ用の整形・確認と返事の判定のテスト
```
