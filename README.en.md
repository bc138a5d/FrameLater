# Saved Screenshots Bot

**English** · [Русский](README.md)

Screenshots are easy to take and easy to forget. Send one to the bot and add a caption if there's something specific you want to remember. The bot replies with a link to a Notion card.

~~~text
Telegram    →  DeepSeek    →  Notion
screenshot     screenshot     text card in
and caption    analysis       the right category
~~~

## How the bot handles screenshots

DeepSeek reads what it can see and uses your caption for context. If you send a screenshot of a game's store page with the caption “Watch the trailer this weekend,” the card will have the game's name and your note.

The bot picks a category or creates one if nothing fits. If the screenshot needs more context, the card goes into Needs review. The bot handles the image in memory and sends it to DeepSeek for analysis. Notion keeps the text.

The bot accepts private messages from one account, identified by its numeric Telegram user ID. Each screenshot in an album gets its own card. The bot checks the Telegram message ID before saving a message it has already received.

## Prerequisites

You need Python 3.10+ and outbound HTTPS access to Telegram, DeepSeek, and Notion. The bot uses long polling. There are no Python package dependencies.

1. Create a bot with [@BotFather](https://t.me/BotFather) and save its token.
2. Create a [DeepSeek API key](https://platform.deepseek.com/api_keys).
3. Create an [internal Notion integration](https://www.notion.com/help/create-integrations-with-the-notion-api), grant **Read content**, **Insert content**, and **Update content**, and add it to your database through the **Connections** menu.

## Notion database

Create an empty database with the exact property names below. You can give the database itself any name. The v1 schema uses the Russian property and status names shown here.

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

Check the Telegram token and Notion schema, then run the bot.

~~~bash
python3 bot.py --check
python3 bot.py
~~~

Send a screenshot in the bot’s private chat. The bot accepts photos and JPEG, PNG, or WebP images sent as files, up to 10 MiB. The first screenshot also tests DeepSeek access and writes to Notion.

## Running on a VPS with systemd

Place the repository at `/opt/saved-screenshots-bot` and configure the `.env` file there. Run these commands from the repository directory.

~~~bash
sudo install -m 644 deploy/saved-screenshots-bot.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now saved-screenshots-bot
sudo journalctl -u saved-screenshots-bot -n 30 --no-pager
~~~

The service runs as a dynamically allocated unprivileged user. Run one service instance per Telegram bot.

## Tests and license

The test suite runs offline with mocked APIs.

~~~bash
python3 -m unittest discover -s tests -v
~~~

[MIT license](LICENSE)
