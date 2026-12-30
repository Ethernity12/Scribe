import unicodedata

from disnake import Member

def normalize(text: str):
    text = unicodedata.normalize('NFKC', text).casefold()
    return ''.join(char for char in text if char.isalnum())

def is_signature_valid(text: str, member: Member) -> bool:
    if text.strip().removeprefix('@').casefold() == member.name:
        return True
    
    text = normalize(text)
    names = (member.global_name, member.name, member.nick)
    signatures = []
    
    for name in names:
        formated_name = normalize(name or '')
        if formated_name:
            signatures.append(formated_name)

    return text in signatures