"""One audited equipment kit. Other kits retain the standard exclusion."""
import hashlib
import re


IMAGE = 'jk-110-kit'
TITLE = 'jk-110 kit'
# Accept the previously checked ancillary sections without bundling third-party
# marketing copy. Any edit to their meaning requires review.
INTRO_DIGEST = '076d97a4f1c960daecb859043a4175bbe69627ba39b96f62f1f7850803a81cd1'
FEATURES_DIGEST = 'f42fb33d87fafd2f630881d196b71c830ac76a02e2ab2a27c1fb3e42a45e317a'

# Quantity and role are both significant; the centre already includes its radio.
CONTENTS = {
    'kompaktalarmzentrale ja-100kr mit funkmodul': 1,
    'funk-bedienteil ja-150e': 1,
    'funk bewegungsmelder ja-150p': 1,
    'funk-magnetkontakt ja-151m': 1,
    'funk innensirene ja-162a': 1,
    'codeträger ja-192 j': 2,
}


def digest(text):
    return hashlib.sha256(' '.join(text.split()).encode()).hexdigest()


def matches(title, description):
    if title != TITLE:
        return False
    lines = [' '.join(line.split()) for line in description.splitlines() if line.strip()]
    if lines.count('inhalt:') != 1 or lines.count('leistungsmerkmale:') > 1:
        return False
    start = lines.index('inhalt:')
    if start and digest(' '.join(lines[:start])) != INTRO_DIGEST:
        return False
    contents = lines[start + 1:]
    if 'leistungsmerkmale:' in contents:
        end = contents.index('leistungsmerkmale:')
        features = ' '.join(contents[end + 1:])
        if (digest(features) != FEATURES_DIGEST
                and features.removeprefix('- ') != 'optionales wählgerät ja-190y nachrüstbar'):
            return False
        contents = contents[:end]

    quantities = {}
    for line in contents:
        row = re.fullmatch(r'([12])\s*[x×]\s*(.+)', line)
        if not row:
            return False
        item = row[2]
        if item == 'codeträge ja-192 j':  # Spelling used in the verified article.
            item = 'codeträger ja-192 j'
        if item in quantities:
            return False
        quantities[item] = int(row[1])
    return quantities == CONTENTS
