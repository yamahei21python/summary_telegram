import os
import asyncio
import argparse
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv

# Telegram & AI Libraries
from telethon import TelegramClient
from telethon.sessions import StringSession
import google.generativeai as genai
from openai import OpenAI

# .env ファイルから環境変数を読み込む
load_dotenv()

# 設定
API_ID = os.getenv("TELEGRAM_API_ID")
API_HASH = os.getenv("TELEGRAM_API_HASH")
STRING_SESSION = os.getenv("TELEGRAM_STRING_SESSION")

# AIプロバイダー設定
AI_PROVIDER = os.getenv("AI_PROVIDER", "GEMINI").upper()

def get_base_prompt(text, hours):
    """
    投資判断に特化したプロンプトテンプレート。
    市場センチメント、アルファの抽出、リスク要因、および投資家への示唆に焦点を当てる。
    """
    return f"""
あなたは10年以上の経験を持つ、仮想通貨専門のヘッジファンド・アナリストです。
以下のTelegramチャンネルの過去{hours}時間分のメッセージ内容を分析し、
投資家の意思決定に直結する「インテリジェンス（高度な情報）」を日本語でレポートしてください。

# 分析対象のテキスト:
{text}

# レポート形式:

1. **センチメント・スナップショット**
   - **全体のトーン**:（強気 / 弱気 / 中立 / 総悲観 / 総楽観 / 困惑）
   - **センチメントスコア**:（-10 から +10 の範囲で評価。-10は極度の恐怖、+10は極度の強欲）
   - **主要なナラティブ**: コミュニティで現在何が最も信じられているか、または話題の源泉となっているか。

2. **アルファ（先行情報・手掛かり）の抽出**
   - **重要イベント/要因**: 価格にプラスの影響を与えそうな、これから起こる出来事や期待。
   - **確度の高い情報**: 単なる噂ではなく、具体的根拠のあるアップデートや、知る人ぞ知る手掛かり。

3. **リスク / FUD 監査**
   - **顕在化したリスク**: 既に発生しているトラブルや、売り圧、ロック解除などのネガティブ要因。
   - **潜在的な懸念点**: コミュニティがまだ気づいていない、または軽視している赤信号（レッドフラグ）。

4. **投資判断への示唆（アナリストの見解）**
   - **戦略的アドバイス**: 取得した情報に基づき、どのようなポジション取りが考えられるか（例：静観、段階的な利確、押し目買い、リスク回避）。
   - **注目すべき数値・レベル**: 特定の価格、TVL、配布枚数など、今後の判断軸となるデータ。

# 制約事項:
- 感情的な書き込み（ムーンボーイ的な発言）は無視し、客観的なデータや推論を重視してください。
- 情報が不十分な場合は、憶測を避け「情報不足」と明記してください。
- 箇条書きを多用し、簡潔かつ構造的にまとめてください。
"""

def summarize_with_gemini(text, hours):
    """Gemini API を使用して要約する"""
    api_key = os.getenv("GEMINI_API_KEY")
    model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-pro")
    
    if not api_key:
        return "エラー: GEMINI_API_KEY が設定されていません。"
    
    genai.configure(api_key=api_key)
    model = genai.GenerativeModel(model_name)
    
    full_prompt = get_base_prompt(text, hours)
    
    print(f"--- Gemini ({model_name}) で投資分析を生成中 ---")
    try:
        response = model.generate_content(full_prompt)
        return response.text
    except Exception as e:
        return f"Gemini でのエラー: {e}"

def summarize_with_glm(text, hours):
    """Z.ai (GLM-5.1) を使用して要約する"""
    api_key = os.getenv("ZAI_API_KEY")
    model_name = os.getenv("ZAI_MODEL", "glm-5.1")
    base_url = os.getenv("ZAI_BASE_URL", "https://api.z.ai/api/coding/paas/v4/")
    
    if not api_key:
        return "エラー: ZAI_API_KEY が設定されていません。"
    
    client = OpenAI(api_key=api_key, base_url=base_url)
    full_prompt = get_base_prompt(text, hours)
    
    print(f"--- GLM ({model_name}) で投資分析を生成中 ---")
    try:
        response = client.chat.completions.create(
            model=model_name,
            messages=[
                {"role": "system", "content": "あなたは仮想通貨専門のヘッジファンド・アナリストです。ノイズの多い会話から投資に役立つインテリジェンスのみを抽出します。"},
                {"role": "user", "content": full_prompt}
            ]
        )
        return response.choices[0].message.content
    except Exception as e:
        return f"GLM でのエラー: {e}"

async def get_messages(client, channel_username, hours):
    """指定されたチャンネルから過去 N 時間分のメッセージを取得する"""
    messages_text = []
    cutoff_time = datetime.now(timezone.utc) - timedelta(hours=hours)
    
    print(f"--- {channel_username} から過去 {hours} 時間のメッセージを取得中 ---")
    
    try:
        async for message in client.iter_messages(channel_username, offset_date=cutoff_time, reverse=True):
            if message.text:
                timestamp = message.date.astimezone(timezone(timedelta(hours=9))).strftime('%H:%M')
                messages_text.append(f"[{timestamp}] {message.text}")
        
        print(f"{len(messages_text)} 件のメッセージを取得しました。")
        return "\n".join(messages_text)
    except Exception as e:
        print(f"メッセージ取得中にエラーが発生しました: {e}")
        return None

async def main():
    parser = argparse.ArgumentParser(description="Telegram チャンネルの過去 N 時間を分析します")
    parser.add_argument("--channel", help="分析するチャンネル名 (@username)")
    parser.add_argument("--hours", type=int, default=24, help="分析対象の時間範囲（時間単位、デフォルト24）")
    parser.add_argument("--notify", action="store_true", help="自分自身の Telegram アカウントに結果を送信する")
    args = parser.parse_args()

    channel = args.channel or os.getenv("DEFAULT_CHANNEL")
    if not channel:
        print("エラー: チャンネル名を指定してください。")
        return

    if not API_ID or not API_HASH:
        print("エラー: Telegram API設定が不足しています。")
        return

    # セッションの選択: StringSession があればそれを使用、なければファイルを使用
    session = StringSession(STRING_SESSION) if STRING_SESSION else 'summary_session'
    client = TelegramClient(session, API_ID, API_HASH)
    
    async with client:
        full_text = await get_messages(client, channel, args.hours)
        
        if not full_text:
            print("メッセージが取得できませんでした。")
            return

        # プロバイダー選択
        if AI_PROVIDER == "GLM":
            summary = summarize_with_glm(full_text, args.hours)
        else:
            summary = summarize_with_gemini(full_text, args.hours)
        
        print("\n" + "="*30)
        print(f" 投資分析レポート ({AI_PROVIDER}): {channel}")
        print("="*30 + "\n")
        print(summary)

        # Telegram 通知 (自分宛)
        if args.notify:
            print("\n--- 自分宛ての Telegram メッセージを送信中 ---")
            header = f"🚀 **投資分析レポート ({AI_PROVIDER}): {channel}**\n(過去 {args.hours} 時間分)\n\n"
            await client.send_message("me", header + summary)
            print("送信完了。")

if __name__ == "__main__":
    asyncio.run(main())
