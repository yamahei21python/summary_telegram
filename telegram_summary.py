import os
import asyncio
import argparse
import sys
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

def log(message):
    """即座に出力されるログ関数"""
    print(message, flush=True)

def get_base_prompt(text, hours):
    """投資判断に特化したプロンプトテンプレート"""
    return f"""
あなたは10年以上の経験を持つ、仮想通貨専門のヘッジファンド・アナリストです。
以下のTelegramチャンネルの過去{hours}時間分のメッセージ内容を分析し、
投資家の意思決定に直結する「インテリジェンス（高度な情報）」を日本語でレポートしてください。

# 分析対象のテキスト:
{text}

# レポート形式:
1. センチメント・スナップショット
2. アルファ（先行情報・手掛かり）の抽出
3. リスク / FUD 監査
4. 投資判断への示唆（アナリストの見解）

# 制約事項:
- 客観的なデータや推論を重視。
- 箇条書きを多用し、簡潔に。
"""

def summarize_with_gemini(text, hours):
    api_key = os.getenv("GEMINI_API_KEY")
    model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-pro")
    
    if not api_key:
        return "エラー: GEMINI_API_KEY が設定されていません。"
    
    genai.configure(api_key=api_key)
    model = genai.GenerativeModel(model_name)
    
    full_prompt = get_base_prompt(text, hours)
    
    log(f"--- Gemini ({model_name}) で投資分析を生成中 ---")
    try:
        response = model.generate_content(full_prompt)
        return response.text
    except Exception as e:
        return f"Gemini でのエラー: {e}"

def summarize_with_glm(text, hours):
    api_key = os.getenv("ZAI_API_KEY")
    model_name = os.getenv("ZAI_MODEL", "glm-5.1")
    base_url = os.getenv("ZAI_BASE_URL", "https://api.z.ai/api/coding/paas/v4/")
    
    if not api_key:
        return "エラー: ZAI_API_KEY が設定されていません。"
    
    client = OpenAI(api_key=api_key, base_url=base_url)
    full_prompt = get_base_prompt(text, hours)
    
    log(f"--- GLM ({model_name}) で投資分析を生成中 ---")
    try:
        response = client.chat.completions.create(
            model=model_name,
            messages=[
                {"role": "system", "content": "あなたは仮想通貨専門のヘッジファンド・アナリストです。"},
                {"role": "user", "content": full_prompt}
            ]
        )
        return response.choices[0].message.content
    except Exception as e:
        return f"GLM でのエラー: {e}"

async def get_messages(client, channel_username, hours):
    messages_text = []
    cutoff_time = datetime.now(timezone.utc) - timedelta(hours=hours)
    
    log(f"--- {channel_username} から過去 {hours} 時間のメッセージを取得中 ---")
    
    try:
        async for message in client.iter_messages(channel_username, offset_date=cutoff_time, reverse=True):
            if message.text:
                timestamp = message.date.astimezone(timezone(timedelta(hours=9))).strftime('%H:%M')
                messages_text.append(f"[{timestamp}] {message.text}")
        
        log(f"{len(messages_text)} 件のメッセージを取得しました。")
        return "\n".join(messages_text)
    except Exception as e:
        log(f"メッセージ取得中にエラーが発生しました: {e}")
        return None

async def main():
    parser = argparse.ArgumentParser(description="Telegram チャンネルの過去 N 時間を分析します")
    parser.add_argument("--channel", help="分析するチャンネル名 (@username)")
    parser.add_argument("--hours", type=int, default=24, help="分析対象の時間範囲（時間単位）")
    parser.add_argument("--notify", action="store_true", help="Telegramに結果を送信する")
    args = parser.parse_args()

    channel = args.channel or os.getenv("DEFAULT_CHANNEL")
    if not channel:
        log("エラー: チャンネル名を指定してください。")
        return

    log(f"初期化中: チャンネル={channel}, 時間={args.hours}, プロバイダー={AI_PROVIDER}")

    if not API_ID or not API_HASH:
        log("エラー: TELEGRAM_API_ID または API_HASH が設定されていません。")
        return

    # セッションの設定
    if STRING_SESSION:
        log("STRING_SESSION を検出しました。これを使用してログインを試みます。")
        session = StringSession(STRING_SESSION)
    else:
        log("STRING_SESSION が見つかりません。通常のセッションファイルを使用します（GitHub Actionsでは失敗する可能性があります）。")
        session = 'summary_session'

    client = TelegramClient(session, API_ID, API_HASH)
    
    log("Telegram クライアントを開始中...")
    try:
        async with client:
            log("ログイン成功。メッセージ取得を開始します。")
            full_text = await get_messages(client, channel, args.hours)
            
            if not full_text:
                log("メッセージが取得できませんでした。")
                return

            if AI_PROVIDER == "GLM":
                summary = summarize_with_glm(full_text, args.hours)
            else:
                summary = summarize_with_gemini(full_text, args.hours)
            
            log("\n" + "="*30)
            log(f" 投資分析レポート ({AI_PROVIDER}): {channel}")
            log("="*30 + "\n")
            log(summary)

            if args.notify:
                log("自分宛てに通知を送信中...")
                header = f"🚀 **投資分析レポート ({AI_PROVIDER}): {channel}**\n(過去 {args.hours} 時間分)\n\n"
                await client.send_message("me", header + summary)
                log("送信完了。")
    except Exception as e:
        log(f"実行中に重大なエラーが発生しました: {e}")

if __name__ == "__main__":
    asyncio.run(main())
