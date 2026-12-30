from datetime import datetime, timezone
from io import BytesIO
import logging
from typing import override

import disnake
from disnake import (
    ApplicationCommandInteraction, Embed, Event, Localized, Member, MessageInteraction, ModalInteraction, Role, ui,
)
from disnake.ext.commands import Cog, InteractionBot, default_member_permissions, slash_command
from disnake.ext.tasks import loop

from modules.configs.palette import Palette
from modules.db.guild_config_repository import GuildConfigRepository
from modules.general.base_cog import BaseCog
from modules.models.postgre.guild_config import GuildConfig
from modules.verification.deadline import can_kick, is_overdue, kick_time, must_sign
from modules.verification.signature import is_signature_valid


SIGN_ID = 'verification:sign'
SIGN_MODAL_ID = 'verification:contract'
SIGNATURE_ID = 'signature'
UNSIGNED_LIMIT = 30

log = logging.getLogger(__name__)


class VerificationConfigError(Exception):
    """The verified role is not chosen or no longer exists."""


class Verification(BaseCog):
    def __init__(self, bot: InteractionBot):
        super().__init__(bot)
        self.guild_config = GuildConfigRepository()
        self.check_deadlines.start()

    @default_member_permissions(administrator=True)
    @slash_command(
        name='verification_panel',
        description=Localized("Send the verification contract.", key="VERIFY_COMMAND"),
    )
    async def verification_panel(self, inter: ApplicationCommandInteraction):
        embed = Embed(title=self.translate('VERIFY_TITLE'), 
                      description=self.translate('VERIFY_CONTRACT'),
                      color=Palette.FACADE)
        embed.set_footer(text=self.translate('VERIFY_FOOTER'))

        await inter.response.defer(ephemeral=True)
        await inter.channel.send('@everyone', embed=embed, components=[self.sign_button()])
        await self.guild_config.save_verification_channel(inter.guild.id, inter.channel.id)
        await inter.edit_original_response(
            embed=self.notice(self.translate('PANEL_SENT', inter.locale), Palette.SUCCESS),
            delete_after=15,
        )

    @default_member_permissions(administrator=True)
    @slash_command(name='verification_unsigned', description=Localized('Show who has not signed the contract.', key='VERIFY_UNSIGNED_COMMAND'),)
    async def check_unsigned(self, inter: ApplicationCommandInteraction):
        await inter.response.defer(ephemeral=True)
        config = await self.guild_config.find(inter.guild.id)
        if self.is_verification_disabled(config):
            await inter.edit_original_response(embed=self.notice(self.translate('VERIFY_UNSIGNED_OFF', inter.locale), Palette.WARNING))
            return
        role = inter.guild.get_role(config.verified_role_id)
        channel = inter.guild.get_channel(config.verification_channel_id)
        if role is None or channel is None: 
            await inter.edit_original_response(embed=self.notice(self.translate('VERIFY_UNSIGNED_OFF', inter.locale), Palette.WARNING))
            return
        started_at = config.verification_started_at
        unsigned = [member for member in channel.members if must_sign(member, role)]
        if not unsigned:
            await inter.edit_original_response(embed=self.notice(self.translate('VERIFY_UNSIGNED_EMPTY', inter.locale), Palette.SUCCESS))
            return
        unsigned.sort(key=lambda member: kick_time(member, started_at))
        now = datetime.now(timezone.utc)
        lines = []
        for member in unsigned[:UNSIGNED_LIMIT]:
            time = kick_time(member, started_at)
            if not can_kick(member):
                line = self.translate('VERIFY_UNSIGNED_CANNOT_KICK', inter.locale, member=member.mention)
            elif now > time:
                line = self.translate('VERIFY_UNSIGNED_OVERDUE', inter.locale, member=member.mention)
            else:
                line = self.translate(
                    'VERIFY_UNSIGNED_LINE', inter.locale, member=member.mention, time=disnake.utils.format_dt(time, 'R')
                )
            lines.append(line)

        files = []
        if len(unsigned) > UNSIGNED_LIMIT:
            lines.append(self.translate('VERIFY_UNSIGNED_MORE', inter.locale, count=len(unsigned) - UNSIGNED_LIMIT))
            files.append(self.unsigned_file(unsigned, started_at))

        embed = Embed(
            title=self.translate('VERIFY_UNSIGNED_TITLE', inter.locale, count=len(unsigned)),
            description='\n'.join(lines),
            color=Palette.FACADE
        )
        await inter.edit_original_response(embed=embed, files=files)

    def sign_button(self) -> ui.Button:
        return ui.Button(
            label=self.translate('VERIFY_BUTTON'),
            emoji='✍️',
            custom_id=SIGN_ID
        )

    @Cog.listener(Event.button_click)
    async def on_sign_button(self, inter: MessageInteraction):
        if inter.data.custom_id != SIGN_ID:
            return

        await inter.response.send_modal(
            title=self.translate('VERIFY_MODAL_TITLE', inter.locale),
            custom_id=SIGN_MODAL_ID,
            components=ui.TextInput(
                label=self.translate('VERIFY_MODAL_LABEL', inter.locale),
                placeholder=self.translate('VERIFY_MODAL_PLACEHOLDER', inter.locale, tag=inter.author.name),
                custom_id=SIGNATURE_ID,
                max_length=100,
            ),
        )

    async def give_role(self, member: Member) -> Role:
        config = await self.guild_config.find(member.guild.id)
        if config is None or config.verified_role_id is None:
            raise VerificationConfigError('verified role is not chosen')

        role = member.guild.get_role(config.verified_role_id)
        if role is None:
            raise VerificationConfigError(f'role {config.verified_role_id} does not exist')

        await member.add_roles(role, reason='Contract signed')
        return role

    @staticmethod
    def is_verification_disabled(config: GuildConfig | None):
        return (
            config is None
            or config.verified_role_id is None
            or config.verification_channel_id is None
            or config.verification_started_at is None
        )

    @staticmethod
    def unsigned_file(unsigned: list[Member], started_at: datetime) -> disnake.File:
        lines = [
            f'{kick_time(member, started_at):%Y-%m-%d %H:%M} UTC  {member.id} [{member}]'
            for member in unsigned
        ]
        return disnake.File(BytesIO('\n'.join(lines).encode()), filename='unsigned.txt')

    @Cog.listener(Event.modal_submit)
    async def on_contract_signed(self, inter: ModalInteraction):
        if inter.custom_id != SIGN_MODAL_ID:
            return

        member, guild = inter.author, inter.guild
        if not is_signature_valid(inter.text_values[SIGNATURE_ID], member):
            await inter.response.send_message(
                embed=self.notice(
                    self.translate('VERIFY_WRONG', inter.locale, tag=member.name),
                    color=Palette.WARNING,
                ),
                ephemeral=True,
                delete_after=30,
            )
            return

        await inter.response.defer(with_message=True, ephemeral=True)

        try:
            role = await self.give_role(member)
        except VerificationConfigError as error:
            log.error('Verification configuration error on server %s [%s]: %s', guild.id, guild.name, error)
        except disnake.Forbidden:
            log.exception(
                'No permission to give the verified role on server %s [%s]: '
                'the bot needs Manage Roles and a role above it', guild.id, guild.name,
            )
        except Exception:
            log.exception('Could not give the verified role to user %s [%s]', member.id, member)
        else:
            log.info('Contract signed: user %s [%s] got role %s [%s]', member.id, member, role.id, role.name)
            await inter.edit_original_response(
                embed=self.notice(self.translate('VERIFY_SIGNED', inter.locale), color=Palette.SUCCESS),
                delete_after=15,
            )
            return

        await inter.edit_original_response(
            embed=self.notice(self.translate('VERIFY_FAILED', inter.locale), color=Palette.ERROR),
        )

    @loop(hours=1)
    async def check_deadlines(self):
        now = datetime.now(timezone.utc)
        for guild in self.bot.guilds:
            try:
                config = await self.guild_config.find(guild.id)
                if self.is_verification_disabled(config):
                    continue
                channel = guild.get_channel(config.verification_channel_id)
                role = guild.get_role(config.verified_role_id)
                if channel is None or role is None:
                    continue
                started_at = config.verification_started_at
                for member in channel.members:
                    if is_overdue(member, role, started_at, now):
                        try:
                            await guild.kick(member, reason='Contract not signed in 24 hours')
                        except disnake.Forbidden:
                            log.warning(
                                'No permission to kick user %s [%s] from server %s [%s]: '
                                'the bot needs Kick Members and a role above theirs',
                                member.id, member, guild.id, guild.name,
                            )
                        except disnake.HTTPException:
                            log.exception(
                                'Discord failed to kick user %s [%s] from server %s [%s]',
                                member.id, member, guild.id, guild.name,
                            )
                        else:
                            log.info(
                                'Kicked user %s [%s] from server %s [%s]: contract not signed in 24 hours',
                                member.id, member, guild.id, guild.name,
                            )
            except Exception:
                log.exception('Could not check signing deadlines on server %s [%s]', guild.id, guild.name)



    @check_deadlines.before_loop
    async def before_loop(self):
        await self.bot.wait_until_ready()

    @override
    def cog_unload(self):
        self.check_deadlines.cancel()
        return super().cog_unload()


def setup(bot: InteractionBot) -> None:
    bot.add_cog(Verification(bot))
