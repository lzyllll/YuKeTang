import json

with open("font_mapping.json", "r", encoding="utf-8") as f:
    mapping = json.load(f)

text = "得动数警长标安门支建"
translated = "".join(mapping.get(char, char) for char in text)

print(translated)
