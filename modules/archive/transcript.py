from disnake import Attachment, TextChannel


MAX_FILESIZE = 20 * 1024 * 1024  # 20 MiB, basic Discord limit
BATCH_SIZE = 10

type Batch = list[Attachment]


def split_batches(attachments_list: list[Attachment]) -> list[Batch]:
    batches: list[Batch] = []
    batch: list[Attachment] = []
    for attachment in attachments_list:
        batch_filesizes = sum([_.size for _ in batch])
        if attachment.size > MAX_FILESIZE:
            continue

        if len(batch) < BATCH_SIZE and batch_filesizes + attachment.size <= MAX_FILESIZE:
            batch.append(attachment)
        else:
            batches.append(batch)
            batch = [attachment]

    if batch:
        batches.append(batch)

    return batches


def attachment_label(attachment: Attachment, skipped_label: str) -> str:
    if attachment.size > MAX_FILESIZE:
        return f'[{attachment.filename}, {skipped_label}]'
    return f'[{attachment.filename}]'


async def build_transcript(channel: TextChannel, skipped_label: str) -> tuple[str, list[Batch]]:
    history: list[str] = []
    attachments: list[Attachment] = []
    async for msg in channel.history(limit=None, oldest_first=True):
        if msg.author == channel.guild.me:
            continue
        attachment_names = " ".join([attachment_label(attachment, skipped_label) for attachment in msg.attachments])
        record = f"[{msg.created_at:%Y-%m-%d %H:%M} UTC] {msg.author.name} ({msg.author.id}): {msg.clean_content} {attachment_names}"
        history.append(record)
        attachments.extend(msg.attachments)
    attachment_batches = split_batches(attachments)
    history_text = '\n'.join(history)
    return history_text, attachment_batches
