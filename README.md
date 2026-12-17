# TG UI

A local web app for browsing and streaming media from one Telegram group. It uses Flask for the web interface and Telethon for Telegram access.

## Requirements

- Python 3.9 or later
- [`uv`](https://docs.astral.sh/uv/)
- A Telegram account that can read the configured group's history

## Setup

1. Create a Telegram API app at [my.telegram.org](https://my.telegram.org).
2. Add these settings to `.env` or your environment:

   ```env
   TELEGRAM_API_ID=your_api_id
   TELEGRAM_API_HASH=your_api_hash
   TG_GROUP=@your_group
   ```

   `TG_GROUP` can be a group's `@username` or numeric ID.
3. Install dependencies:

   ```sh
   uv sync
   ```

## Run

Start the app:

```sh
uv run tg-ui
```

You can also run `uv run python -m app`. Open [http://localhost:5000](http://localhost:5000) and sign in to Telegram. The configured group's library appears after login.

## Optional TMDB metadata

Set `TMDB_ACCESS_TOKEN` or `TMDB_API_KEY` to show movie and TV metadata. Set `TMDB_LANGUAGE` to change the default language (`en-US`). Metadata is cached locally.

## Data and settings

- Telegram session: `~/tg_ui_session`
- Media index: `~/tg_library.db`
- Host: `127.0.0.1` by default; change with `TG_UI_HOST`.

The app browses and streams media from `TG_GROUP`. It does not provide chat browsing, messaging, or downloads. If the group cannot be resolved, check its ID and confirm your account is a member.
