# A personal collection of finds and screenshots

**English** · [Русский](README.md)

Found something interesting? Take a screenshot and send it to the Telegram bot. FrameLater reads the image, takes your caption into account, and saves the find in the right Notion category so you can easily come back to it.

~~~text
Telegram    →  DeepSeek    →  Notion
screenshot     screenshot     text card in
and caption    analysis       the right category
~~~

## How the bot handles screenshots

DeepSeek reads what it can see and uses your caption for context. If you send a screenshot of a game's store page with the caption “Watch the trailer this weekend,” the card will have the game's name and your note.

The bot picks a category or creates one if nothing fits. If the screenshot needs more context, the card goes into Needs review. The bot handles the image in memory and sends it to DeepSeek for analysis. Notion keeps the text.

The bot accepts private messages from one account, identified by its numeric Telegram user ID. By default, each screenshot gets its own card.

## In Telegram

Send /start once to open the persistent keyboard for search, queue status, and help. [Changelog](CHANGELOG.md).

* **One find across several screenshots.** Send them as an album. Write `в одну карточку` on the first line of a caption and add any context on the next line. Combined albums have a 20 MiB limit.
* **Edit a card.** Tap **Категория** (Category) or **Уточнить суть** (Edit summary) below the bot's reply and answer its question. Editing the summary replaces the text in **Что сохранить** and preserves your original caption. **Просмотрено** (Viewed) updates the status in Notion.
* **Search by meaning.** Try `/search music for a workout`. The bot reads the current cards from Notion and sends their text to DeepSeek in batches of 16. Tap any of the top five matches to open it. Larger collections take more time and API usage per search.
* **Check the queue.** Use `/status` to see pending items and retries. The bot retries temporary failures after a delay. A SQLite queue keeps message metadata, captions, and Telegram file IDs across restarts. Images are processed in memory.

## Prerequisites

You need Python 3.10+ and outbound HTTPS access to Telegram, DeepSeek, and Notion. The bot uses long polling. There are no Python package dependencies.

1. Create a bot with [@BotFather](https://t.me/BotFather) and save its token.
2. Create a [DeepSeek API key](https://platform.deepseek.com/api_keys).
3. Create an [internal Notion integration](https://www.notion.com/help/create-integrations-with-the-notion-api), grant **Read content**, **Insert content**, and **Update content**, and add it to your database through the **Connections** menu.

## Notion database

Create an empty database with the exact property names below. You can give the database itself any name. The schema uses the Russian property and status names shown here.

| Property name | Notion type | What it stores |
| --- | --- | --- |
| Название | Title | Card title. Rename the default **Name** property |
| Категория | Select | The category the bot selects or adds |
| Что сохранить | Text | A short description of the material |
| Мой комментарий | Text | Your Telegram caption |
| Источник | Text | A URL, author, or handle visible in the screenshot |
| Статус | Select | The state of the card |

Add the options **К просмотру** (To view), **Разобрать** (Needs review), and **Просмотрено** (Viewed) to **Статус**. You can add a filtered view for each status. Category options appear as you save screenshots.

On its first run the bot adds **Telegram message ID** for replay detection. You can hide that property in your views.

## Configuration

From the repository directory, create a private settings file.

~~~bash
umask 077
test -e .env || cp .env.example .env
chmod 600 .env
nano .env
~~~

| Variable | Value |
| --- | --- |
| `TELEGRAM_BOT_TOKEN` | Bot token from BotFather |
| `TELEGRAM_ALLOWED_USER_ID` | Numeric Telegram user ID of the owner |
| `NOTION_TOKEN` | Internal integration token |
| `NOTION_DATABASE` | Database URL from **Copy link**, or its ID |
| `DEEPSEEK_API_KEY` | DeepSeek API key |
| `DEEPSEEK_MODEL` | Optional. Defaults to `deepseek-flash` |
| `NOTION_DATA_SOURCE_ID` | The data source ID if the database has several sources |

You can find your Telegram ID in the `personal_information.user_id` field of a Telegram Desktop JSON export. [Telegram documentation](https://core.telegram.org/import-export)

For a manual run, check access to Telegram, your Notion database, and your DeepSeek model.

~~~bash
python3 bot.py --check
python3 bot.py
~~~

Send a screenshot in the bot’s private chat. The bot accepts photos and JPEG, PNG, or WebP images sent as files, up to 10 MiB. The first screenshot also tests DeepSeek access and writes to Notion.

## Install on a VPS

Fill in `.env` and run these commands from the repository root on Linux with systemd:

~~~bash
sudo ./deploy/install.sh
sudo systemctl status saved-screenshots-bot --no-pager
~~~

On the first install, the script copies your settings to `/etc/framelater/bot.env`. Edit that file for later changes. To upgrade, run the installer from the new checkout. It checks the configuration, switches the service to the new build, and waits for a successful Telegram update poll. If startup fails, it restores the previous service.

The service runs as an unprivileged user. Its queue lives in `/var/lib/saved-screenshots-bot`. Manual runs use `state/` next to the code. Run one instance per bot token.

## Tests and license

The test suite runs offline with mocked APIs.

~~~bash
python3 -m unittest discover -s tests -v
~~~

[MIT license](LICENSE)
