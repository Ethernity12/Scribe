<div align="center">

# Scribe

**A ticket bot for a Discord roleplay server**

![Python 3.13](https://img.shields.io/badge/Python-3.13-FACADE?style=flat-square&labelColor=2b2d31)
![disnake 2.12](https://img.shields.io/badge/disnake-2.12-FACADE?style=flat-square&labelColor=2b2d31)
![PostgreSQL 19](https://img.shields.io/badge/PostgreSQL-19-A8DFC0?style=flat-square&labelColor=2b2d31)
[![MIT license](https://img.shields.io/badge/license-MIT-FFD28A?style=flat-square&labelColor=2b2d31)](LICENSE)

[Discord setup](#discord-setup) · [Configuration](#configuration) · [Running](#running) · [Development](#development)

</div>

Someone broke the rules, or a player wants to submit a character. They press a button, and Scribe opens a private channel for them. They describe everything there and press “Open discussion”, and only then Scribe calls the people who handle it. When everything is sorted out, another button closes the ticket.

The bot speaks English, Russian and Ukrainian: personal replies follow each player's Discord language, everything else uses the language you choose. It is built for one server.

## How it works

There are two kinds of tickets, reports and applications, and a player can have one of each open at a time.

Moderators sometimes delete a channel instead of pressing the button. Scribe notices and looks up in the audit log who did it. If it was offline at the time, it catches up when that player opens their next ticket.

When a ticket is closed, Scribe can save it to an archive channel: who opened it, who closed it, the whole conversation as a text file, and the attachments in a thread underneath. If saving fails, the ticket stays open, so nothing is lost.

> [!NOTE]
> Only tickets closed with the button are archived. If someone deletes the channel by hand, the messages are gone. Files over 20 MiB are not saved, the text file only mentions them.

### New members

Scribe can also check new members. They press a button under a joke contract, sign it with their Discord username and get a role that opens the server.

Those who see the contract's channel and have not signed within 24 hours are kicked. The time counts from the moment you send the contract, or from joining for those who came later. The bot checks once an hour.

> [!WARNING]
> This applies to everyone who sees the channel, not only to newcomers. Before sending the contract on a server that already has members, give the role to those who must stay.

### Announcements

Administrators can publish a message on behalf of the bot, for example a holiday greeting. `/announce` opens a form with a text above the embed, a title, the text itself, an image and a color. First you see a private preview, which you can edit or publish to the channel you are in.

To ping someone, write `@everyone` or `@Role name` in the text above the embed. Mentions inside the embed notify nobody.

## Discord setup

1. Create an application in the [Developer Portal](https://discord.com/developers/applications). On the **Bot** page, copy the token and turn on **Server Members Intent** and **Message Content Intent**. The bot won't start without them.
2. Invite it to your server with the `bot` and `applications.commands` scopes.
3. Make two categories, one for reports and one for applications. Hide them from `@everyone` and open them to the roles that will answer. New ticket channels copy these permissions, and the bot adds the player.
4. If you want an archive, make a text channel for it and hide it from players: tickets can hold personal things.
5. If you want to check new members, make a role for those who signed and a channel for the contract. Put the bot's own role above that role, otherwise it can't give it.
6. Give the bot's role the permissions below.

| Permission | What it's for |
|---|---|
| View Channels, Send Messages, Embed Links | the panel, ticket messages and announcements |
| Manage Channels | creating and deleting ticket channels |
| Manage Roles | letting the player into their ticket, giving the role to new members |
| Attach Files, Read Message History | saving tickets to the archive, and passing them on to the player: a bot can only grant what it has. Attach Files is also for images in announcements |
| Create Public Threads, Send Messages in Threads | attachments in the archive |
| Mention @everyone, @here, and All Roles | pinging roles that members can't mention |
| Kick Members | removing those who have not signed the contract |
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

1. Run `/start_configuration`. It has a page for reports, a page for applications, a page for the archive and a page for new members. Choose the categories where tickets open, the roles to ping, the archive channel and the role for signing the contract. Every choice is saved right away. Without an archive channel, tickets close without being saved.
2. Go to the channel where the panel should be, run `/ticket_panel` and choose the ticket type. Reports and applications have separate panels, so run it once for each.
3. To check new members, run `/verification_panel` in the channel for the contract. It pings `@everyone` and starts the 24 hours; sending it again starts them over. `/verification_unsigned` shows who has not signed and when they will be kicked. The page for new members has a button to switch the kicks off.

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
