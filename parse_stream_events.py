import re
import json

vtt_path = r'C:\Users\Harsh\.gemini\antigravity\scratch\AI_Clipping_System\speed_sub.en.vtt'

cue_header = re.compile(r'(\d{2}:\d{2}:\d{2}\.\d{3})\s+-->\s+(\d{2}:\d{2}:\d{2}\.\d{3})')

def to_sec(ts):
    h, m, s = ts.split(':')
    return int(h)*3600 + int(m)*60 + float(s)

def to_ts(sec):
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    return f'{h:02d}:{m:02d}:{s:02d}'

cues = []
with open(vtt_path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

i = 0
while i < len(lines):
    line = lines[i].strip()
    m = cue_header.search(line)
    if m:
        start_ts, end_ts = m.group(1), m.group(2)
        text_lines = []
        i += 1
        while i < len(lines) and lines[i].strip() and not cue_header.search(lines[i]):
            clean = re.sub(r'<[^>]+>', '', lines[i]).strip()
            if clean and clean != '[music]':
                text_lines.append(clean)
            i += 1
        if text_lines:
            cue_text = ' '.join(text_lines)
            cues.append({
                'start_sec': to_sec(start_ts),
                'end_sec': to_sec(end_ts),
                'start_ts': start_ts,
                'end_ts': end_ts,
                'text': cue_text
            })
    else:
        i += 1

print(f"Total parsed cues: {len(cues)}")

# Let's search for interesting events & easter eggs
keywords = {
    'easter_egg': ['easter egg', 'easter', 'eggs'],
    'ufo_alien': ['ufo', 'alien', 'aliens', 'spaceship', 'flying saucer'],
    'ghost_supernatural': ['ghost', 'haunted', 'spirit', 'demon', 'zombie'],
    'secret_locations': ['secret', 'hidden', 'bunker', 'laboratory', 'tunnel', 'submarine', 'underwater', 'shipwreck'],
    'characters_lore': ['tommy', 'vercetti', 'scarface', 'mansion', 'lucia', 'jason', 'michael', 'trevor', 'franklin', 'cj'],
    'hype_discovery': ['found it', 'we found', 'there it is', 'look at that', 'holy shit', 'what is that', 'oh my god', 'what the fuck is that', 'yo look', 'look at this']
}

hits = []
for cue in cues:
    txt = cue['text'].lower()
    matched_cats = []
    matched_words = []
    for cat, words in keywords.items():
        for w in words:
            # check word boundary
            if re.search(r'\b' + re.escape(w) + r'\b', txt):
                matched_cats.append(cat)
                matched_words.append(w)
    if matched_cats:
        hits.append({
            'start_sec': cue['start_sec'],
            'end_sec': cue['end_sec'],
            'start_ts': cue['start_ts'],
            'categories': list(set(matched_cats)),
            'words': list(set(matched_words)),
            'text': cue['text']
        })

print(f"Total keyword hits: {len(hits)}")

# Cluster hits that occur within 60s of each other
clusters = []
curr = []
for h in hits:
    if not curr:
        curr.append(h)
    else:
        if h['start_sec'] - curr[-1]['start_sec'] <= 75:
            curr.append(h)
        else:
            clusters.append(curr)
            curr = [h]
if curr:
    clusters.append(curr)

print(f"Total clusters found: {len(clusters)}")

# Score and rank clusters
ranked_moments = []
for c in clusters:
    start_sec = c[0]['start_sec']
    end_sec = c[-1]['end_sec']
    dur = end_sec - start_sec
    cats = set()
    words = set()
    texts = []
    for item in c:
        cats.update(item['categories'])
        words.update(item['words'])
        texts.append(item['text'])
    
    unique_text = ' '.join(list(dict.fromkeys(texts)))
    
    # Priority weighting
    score = len(c) * 2
    if 'easter_egg' in cats:
        score += 30
    if 'ufo_alien' in cats:
        score += 25
    if 'ghost_supernatural' in cats:
        score += 25
    if 'secret_locations' in cats:
        score += 20
    if 'characters_lore' in cats:
        score += 15
    if 'hype_discovery' in cats:
        score += 15
        
    ranked_moments.append({
        'start_sec': start_sec,
        'end_sec': end_sec,
        'start_ts': to_ts(start_sec),
        'end_ts': to_ts(end_sec),
        'duration': int(dur),
        'hit_count': len(c),
        'categories': list(cats),
        'words': list(words),
        'score': score,
        'summary': unique_text[:150]
    })

ranked_moments.sort(key=lambda x: x['score'], reverse=True)

print("\n--- TOP 25 MOMENTS IN STREAM ---")
for idx, m in enumerate(ranked_moments[:25]):
    print(f"#{idx+1} [{m['start_ts']} - {m['end_ts']}] Score: {m['score']} Cats: {m['categories']}")
    print(f"   Keywords: {m['words']}")
    print(f"   Summary: {m['summary']}...\n")

with open(r'C:\Users\Harsh\.gemini\antigravity\scratch\AI_Clipping_System\ranked_moments.json', 'w', encoding='utf-8') as f:
    json.dump(ranked_moments, f, indent=2)
