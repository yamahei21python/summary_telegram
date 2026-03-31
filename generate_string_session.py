import os
from telethon import TelegramClient
from telethon.sessions import StringSession
from dotenv import load_dotenv

# .env を読み込む
load_dotenv()

API_ID = os.getenv("TELEGRAM_API_ID")
API_HASH = os.getenv("TELEGRAM_API_HASH")

async def main():
    print("--- Telegram String Session 生成スクリプト ---")
    print("GitHub Actions 等でパスワードなしでログインするためのキーを生成します。")
    
    if not API_ID or not API_HASH:
        print("エラー: .env に TELEGRAM_API_ID と TELEGRAM_API_HASH を設定してください。")
        return

    # StringSession を使用してログインを試行
    async with TelegramClient(StringSession(), API_ID, API_HASH) as client:
        # 現在のセッション文字列を取得
        session_str = client.session.save()
        
        print("\n" + "="*50)
        print("以下があなたの STRING_SESSION キーです。大切に保管してください。")
        print("="*50)
        print(f"\n{session_str}\n")
        print("="*50)
        print("この文字列をコピーして、GitHub の Secrets (TELEGRAM_STRING_SESSION) に登録してください。")
        print("注意: この文字列があれば、誰でもあなたのアカウントにアクセスできます。絶対に公開しないでください。")

if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
