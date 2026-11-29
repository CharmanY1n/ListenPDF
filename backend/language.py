import re


HAN = r"\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U000323af"
HAN_CHARACTER = re.compile(rf"[{HAN}]")


def chinese_text(text):
    han_count = len(HAN_CHARACTER.findall(text))
    return han_count > 0 and han_count * 3 >= sum(character.isalpha() for character in text)
