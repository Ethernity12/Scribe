import logging

import disnake
from disnake import (
    ApplicationCommandInteraction, Embed, Event, Localized, Member, MessageInteraction, ModalInteraction, Role, ui,
)
from disnake.ext.commands import Cog, InteractionBot, default_member_permissions, slash_command

from modules.configs.palette import Palette
from modules.db.guild_config_repository import GuildConfigRepository
from modules.general.base_cog import BaseCog
from modules.verification.signature import is_signature_valid


SIGN_ID = 'verification:sign'
SIGN_MODAL_ID = 'verification:contract'
SIGNATURE_ID = 'signature'

log = logging.getLogger(__name__)


class VerificationConfigError(Exception):
    """The verified role is not chosen or no longer exists."""


class Verification(BaseCog):
    def __init__(self, bot: InteractionBot):
        super().__init__(bot)
        self.guild_config = GuildConfigRepository()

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
        await inter.channel.send(embed=embed, components=[self.sign_button()])
        await inter.edit_original_response(
            embed=self.notice(self.translate('PANEL_SENT', inter.locale), Palette.SUCCESS),
            delete_after=15,
        )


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


def setup(bot: InteractionBot) -> None:
    bot.add_cog(Verification(bot))
