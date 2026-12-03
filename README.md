# ハローアシスタント

「ハロー、アシスタント」と呼ぶと、声で答えてくれる自分専用の AI（Mac 用）。

- 耳: Mac のマイク → silero-vad で発話を切り出し → Whisper large-v3-turbo（mlx、Mac 内で処理）
- 頭: ログイン済みの Claude Code（`claude -p`、API キー不要）。会話はつながっていて、必要なら Web 検索もする
- 声: Hugging Face の Qwen3-TTS（mlx-audio、Mac 内で合成）が `assets/voice_ref.wav` の声をまねて読む。手本は Qwen3-TTS VoiceDesign で「落ち着いた20代の女性」として作った声。文ができた順に読むので、返事の頭が早く出る（1文 約2秒）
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

## 設定（環境変数）

| 変数 | 既定 | 意味 |
|---|---|---|
| `ASSISTANT_MIC` | `mac` | `mac` = MacBook のマイク / `headphones` = ヘッドホンのマイク / 機器名の一部 |
| `ASSISTANT_MODEL` | `haiku` | `sonnet` にすると賢くなるが少し遅い |
| `ASSISTANT_SPEED` | `1.25` | 話す速さ（大きいほど速い。高さは変えずに縮める） |
| `ASSISTANT_TTS` | `qwen` | `sbv2` にすると前の Style-Bert-VITS2 の声 |
| `ASSISTANT_QWEN_REF` / `ASSISTANT_QWEN_REF_TEXT` | `assets/voice_ref.wav` | まねる声の手本と、その中で言っている文。数秒の wav なら何でもよい |
| `ASSISTANT_STYLE` | `Neutral` | sbv2 のとき: `Happy` `Sad` `Angry` など |
| `ASSISTANT_VOICE_DIR` / `ASSISTANT_VOICE_FILE` | `jvnv-F1-jp` | sbv2 のとき: `jvnv-F2-jp` など別の声。`ASSISTANT_VOICE_REPO` で別の Style-Bert-VITS2 モデルも使える |

ヘッドホンのマイクを使うと、Bluetooth が通話用の方式に切り替わって音質が落ちる。なので既定では Mac のマイクで聞き、ヘッドホンには声だけを流す。

Qwen3-TTS は Apache-2.0。JVNV の声モデルは CC BY-SA 4.0。

```sh
uv run pytest   # 呼びかけ判定・文の区切り・読み上げ用の整形のテスト
```
