# Changelog

## Unreleased

- Понятные сообщения об ошибках DeepSeek, Notion и Telegram, включая исчерпанный баланс DeepSeek API.
- Clear error messages for DeepSeek, Notion, and Telegram, including insufficient DeepSeek API balance.

## Unreleased · v2

### Русский

- Постоянное меню Telegram с кнопками «Найти находку», «Очередь» и «Как пользоваться». Открой его через /start.
- Поиск по смыслу с кнопками результатов и повторного поиска. Действия с карточкой и ссылка на Notion доступны под ответом бота.
- Очередь можно обновить прямо в сообщении. SQLite хранит задания между перезапусками, а временные ошибки запускают повторную попытку.
- Альбом можно сохранить как отдельные карточки или собрать в одну с подписью «в одну карточку».
- Установщик для systemd проверяет настройки и восстанавливает прежний сервис при сбое запуска.

### English

- A persistent Telegram keyboard for finding cards, checking the queue, and getting help. Open it with /start.
- Semantic search with buttons for matches and a new search. Card actions and the Notion link appear below the bot's reply.
- Refresh the queue in place. SQLite keeps jobs across restarts, and temporary failures trigger retries.
- Save an album as separate cards or combine it into one with the caption «в одну карточку».
- The systemd installer checks the configuration and restores the previous service if startup fails.
