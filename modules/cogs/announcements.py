from io import BytesIO
import logging
from pathlib import PurePosixPath
from urllib.parse import urlparse

import disnake
from disnake import (
    AllowedMentions, ApplicationCommandInteraction, ButtonStyle, Embed, Event, File, Guild, Localized, Message,
    MessageInteraction, ModalInteraction, SelectOption, TextInputStyle, ui,
)
from disnake.ext.commands import Cog, InteractionBot, default_member_permissions, slash_command

from modules.configs.palette import Palette
from modules.general.base_cog import BaseCog


ANNOUNCE_MODAL_ID = 'announcement:compose'
PUBLISH_ID = 'announcement:publish'
EDIT_ID = 'announcement:edit'
CONTENT_ID = 'content'
TITLE_ID = 'title'
TEXT_ID = 'text'
IMAGE_ID = 'image'
COLOR_ID = 'color'

IMAGE_EXTENSIONS = {'image/png': 'png', 'image/jpeg': 'jpg', 'image/gif': 'gif', 'image/webp': 'webp'}
COLORS = {Palette.FACADE: 'ANNOUNCE_COLOR_FACADE', Palette.NY: 'ANNOUNCE_COLOR_NY'}

log = logging.getLogger(__name__)


class Announcements(BaseCog):
    """The draft is the private preview message itself, so it is not stored anywhere else."""

    def __init__(self, bot: InteractionBot):
        super().__init__(bot)
        self.publishing: set[int] = set()  # previews being published, a repeated press is ignored

    @default_member_permissions(administrator=True)
    @slash_command(
        name='announce',
        description=Localized('Publish an announcement on behalf of the bot.', key='ANNOUNCE_COMMAND'),
    )
    async def announce(self, inter: ApplicationCommandInteraction):
        await self.send_form(inter)

    async def send_form(
        self, inter: ApplicationCommandInteraction | MessageInteraction, draft: Message | None = None
    ) -> None:
        """Open the form. With `draft` the texts are filled in from the preview."""
        embed = draft.embeds[0] if draft else Embed(color=Palette.FACADE)
        await inter.response.send_modal(
            title=self.translate('ANNOUNCE_MODAL_TITLE', inter.locale),
            custom_id=ANNOUNCE_MODAL_ID,
            components=[
                ui.Label(
                    self.translate('ANNOUNCE_CONTENT_LABEL', inter.locale),
                    ui.TextInput(
                        custom_id=CONTENT_ID,
                        style=TextInputStyle.paragraph,
                        value=draft.content or None if draft else None,
                        required=False,
                        max_length=1000,  # role names become longer mentions, the message limit is 2000
                    ),
                    description=self.translate('ANNOUNCE_CONTENT_HINT', inter.locale),
                ),
                ui.Label(
                    self.translate('ANNOUNCE_TITLE_LABEL', inter.locale),
                    ui.TextInput(custom_id=TITLE_ID, value=embed.title, required=False, max_length=256),
                ),
                ui.Label(
                    self.translate('ANNOUNCE_TEXT_LABEL', inter.locale),
                    ui.TextInput(
                        custom_id=TEXT_ID,
                        style=TextInputStyle.paragraph,
                        value=embed.description,
                        max_length=4000,
                    ),
                ),
                ui.Label(
                    self.translate('ANNOUNCE_IMAGE_LABEL', inter.locale),
                    ui.FileUpload(custom_id=IMAGE_ID, min_values=0, required=False),
                    description=self.translate('ANNOUNCE_IMAGE_HINT', inter.locale),
                ),
                ui.Label(
                    self.translate('ANNOUNCE_COLOR_LABEL', inter.locale),
                    ui.StringSelect(
                        custom_id=COLOR_ID,
                        options=[
                            SelectOption(
                                label=self.translate(key, inter.locale),
                                value=color.name,
                                default=embed.color.value == color,
                            )
                            for color, key in COLORS.items()
                        ],
                    ),
                ),
            ],
        )

    def preview_buttons(self, inter: ModalInteraction) -> list[ui.Button]:
        return [
            ui.Button(
                label=self.translate('ANNOUNCE_PUBLISH', inter.locale), style=ButtonStyle.green, custom_id=PUBLISH_ID,
            ),
            ui.Button(label=self.translate('ANNOUNCE_EDIT', inter.locale), custom_id=EDIT_ID),
        ]

    @staticmethod
    def mention_roles(text: str, guild: Guild) -> str:
        """Turn `@Role name` into a mention: Discord does not do it for text typed in a modal."""
        roles = [role for role in guild.roles if not role.is_default()]
        for role in sorted(roles, key=lambda role: len(role.name), reverse=True):
            text = text.replace(f'@{role.name}', role.mention)
        return text

    async def draft_image(self, draft: Message | None) -> File | None:
        """The preview's image as a new file: a link to a private message's file stops working."""
        if draft is None or draft.embeds[0].image.url is None:
            return None
        url = draft.embeds[0].image.url
        return File(BytesIO(await self.bot.http.get_from_cdn(url)), filename=PurePosixPath(urlparse(url).path).name)

    @Cog.listener(Event.modal_submit)
    async def on_announcement_composed(self, inter: ModalInteraction):
        if inter.custom_id != ANNOUNCE_MODAL_ID:
            return

        draft = inter.message  # None when the form was opened by the command
        await inter.response.defer(with_message=draft is None, ephemeral=True)

        embed = Embed(
            title=inter.text_values[TITLE_ID] or None,
            description=inter.text_values[TEXT_ID],
            color=Palette[inter.resolved_values[COLOR_ID][0]],
        )
        problem = None
        try:
            uploaded = inter.resolved_values.get(IMAGE_ID)
            if uploaded and uploaded[0].content_type not in IMAGE_EXTENSIONS:
                problem = 'ANNOUNCE_NOT_IMAGE'
            elif uploaded and uploaded[0].size > inter.guild.filesize_limit:
                problem = 'ANNOUNCE_IMAGE_TOO_BIG'

            if uploaded and problem is None:
                name = f'image.{IMAGE_EXTENSIONS[uploaded[0].content_type]}'
                image = File(BytesIO(await uploaded[0].read()), filename=name)
            else:
                image = await self.draft_image(draft)
            if image is not None:
                embed.set_image(file=image)
        except Exception:
            log.exception('Could not load the announcement image of user %s [%s]', inter.author.id, inter.author)
            problem = 'ANNOUNCE_IMAGE_FAILED'

        await inter.edit_original_response(
            content=self.mention_roles(inter.text_values[CONTENT_ID], inter.guild) or None,
            embed=embed,
            attachments=[],
            components=self.preview_buttons(inter),
            allowed_mentions=AllowedMentions.none(),
        )
        if problem is not None:
            await inter.followup.send(
                embed=self.notice(self.translate(problem, inter.locale), Palette.WARNING), ephemeral=True,
            )

    @Cog.listener(Event.button_click)
    async def on_preview_button(self, inter: MessageInteraction):
        if inter.data.custom_id == EDIT_ID:
            await self.send_form(inter, inter.message)
        elif inter.data.custom_id == PUBLISH_ID:
            await inter.response.defer()
            if inter.message.id in self.publishing:
                return
            self.publishing.add(inter.message.id)
            try:
                await self.publish(inter)
            finally:
                self.publishing.discard(inter.message.id)

    async def publish(self, inter: MessageInteraction) -> None:
        draft, author, channel = inter.message, inter.author, inter.channel
        try:
            embed = Embed(
                title=draft.embeds[0].title, description=draft.embeds[0].description, color=draft.embeds[0].color,
            )
            image = await self.draft_image(draft)
            if image is not None:
                embed.set_image(file=image)
            await channel.send(
                draft.content or None, embed=embed, allowed_mentions=AllowedMentions(everyone=True, roles=True, users=True),
            )
        except Exception:
            log.exception(
                'Could not publish an announcement in channel %s [%s]: if it is a permission error, '
                'the bot needs View Channel, Send Messages, Embed Links and Attach Files', channel.id, channel.name,
            )
            await inter.followup.send(
                embed=self.notice(self.translate('ANNOUNCE_FAILED', inter.locale), Palette.ERROR), ephemeral=True,
            )
            return

        log.info(
            'Announcement published: user %s [%s], channel %s [%s]', author.id, author, channel.id, channel.name,
        )
        await inter.edit_original_response(
            content=None,
            embed=self.notice(self.translate('ANNOUNCE_SENT', inter.locale), Palette.SUCCESS),
            attachments=[],
            components=[],
            delete_after=15,
        )


def setup(bot: InteractionBot) -> None:
    bot.add_cog(Announcements(bot))
