<div align="center">

# Scribe

**A ticket bot for a Discord roleplay server**

![Python 3.13](https://img.shields.io/badge/Python-3.13-FACADE?style=flat-square&labelColor=2b2d31)
![disnake 2.12](https://img.shields.io/badge/disnake-2.12-FACADE?style=flat-square&labelColor=2b2d31)
![PostgreSQL 19](https://img.shields.io/badge/PostgreSQL-19-A8DFC0?style=flat-square&labelColor=2b2d31)
[![MIT license](https://img.shields.io/badge/license-MIT-FFD28A?style=flat-square&labelColor=2b2d31)](LICENSE)

[Discord setup](#discord-setup) · [Configuration](#configuration) · [Running](#running) · [Development](#development)

</div>

Someone broke the rules, or a player wants to submit a character. They press a button, and Scribe opens a private channel for them and calls the people who handle it. When everything is sorted out, another button closes the ticket.

The bot speaks English, Russian and Ukrainian: personal replies follow each player's Discord language, everything else uses the language you choose. It is built for one server.

## How it works

There are two kinds of tickets, reports and applications, and a player can have one of each open at a time.

Moderators sometimes delete a channel instead of pressing the button. Scribe notices and looks up in the audit log who did it. If it was offline at the time, it catches up when that player opens their next ticket.

When a ticket is closed, Scribe can save it to an archive channel: who opened it, who closed it, the whole conversation as a text file, and the attachments in a thread underneath. If saving fails, the ticket stays open, so nothing is lost.

> [!NOTE]
> Only tickets closed with the button are archived. If someone deletes the channel by hand, the messages are gone. Files over 20 MiB are not saved, the text file only mentions them.

## Discord setup

1. Create an application in the [Developer Portal](https://discord.com/developers/applications). On the **Bot** page, copy the token and turn on **Server Members Intent** and **Message Content Intent**. The bot won't start without them.
2. Invite it to your server with the `bot` and `applications.commands` scopes.
3. Make two categories, one for reports and one for applications. Hide them from `@everyone` and open them to the roles that will answer. New ticket channels copy these permissions, and the bot adds the player.
4. If you want an archive, make a text channel for it and hide it from players: tickets can hold personal things.
5. Give the bot's role the permissions below.

| Permission | What it's for |
|---|---|
| View Channels, Send Messages, Embed Links | the panel and ticket messages |
| Manage Channels | creating and deleting ticket channels |
| Manage Roles | letting the player into their ticket |
| Attach Files, Read Message History | saving tickets to the archive, and passing them on to the player: a bot can only grant what it has |
| Create Public Threads, Send Messages in Threads | attachments in the archive |
| Mention @everyone, @here, and All Roles | pinging roles that members can't mention |
| View Audit Log | finding out who deleted a channel |

## Configuration

Copy the example file, then fill it in. Start with `TOKEN` and `DB_PASSWORD`:

```bash
cp .env.example .env
openssl rand -hex 24   # a good password for the database
```

> [!IMPORTANT]
> Set the password before the first start. Postgres remembers the one it was created with, and changing `.env` later won't update it.

`BOT_LANGUAGE` sets the language of the panel and ticket messages: `en-US`, `ru` or `uk`.

`GUILD_ID` is your server. Turn on Developer Mode in Discord, then right-click the server and copy its ID.

Categories and roles are chosen in Discord once the bot is running.

## Running

With Docker installed, one command starts the database, applies the migrations and launches the bot:

```bash
docker compose up -d --build
```

Then finish the setup in Discord. Only administrators can see these commands:

1. Run `/start_configuration`. It has a page for reports, a page for applications and a page for the archive. Choose the categories where tickets open, the roles to ping and the archive channel. Every choice is saved right away. Without an archive channel, tickets close without being saved.
2. Go to the channel where the panel should be and run `/ticket_panel`.

You can change the settings the same way at any time, without a restart.

| To do this | Run |
|---|---|
| Watch the logs | `docker compose logs -f bot` |
| Update after pulling new code | `docker compose up -d --build` |
| Stop everything | `docker compose stop` |

To back up the database:

```bash
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > backup.sql
```

> [!WARNING]
> `docker compose down -v` deletes the database along with every record in it.

## Development

Here only the database runs in Docker, and you start the bot yourself. You'll need Python 3.13 and [uv](https://docs.astral.sh/uv/).

The database port is closed by default. To open it on your own machine, create `docker-compose.override.yml` (git ignores it):

```yaml
services:
  db:
    ports:
      - "127.0.0.1:${DB_PORT:-5432}:5432"
```

Then:

```bash
uv venv --python 3.13
uv pip install -r requirements.txt
docker compose up -d db
.venv/bin/alembic upgrade head
.venv/bin/python main.py
```

Before starting the bot this way, stop the one in Docker with `docker compose stop bot`. Two copies with the same token will both answer every button press.

## License

[MIT](LICENSE)
