#!/usr/bin/env python3
"""Subtitle toolkit: extract, build (mono / bilingual), merge two files, clean OCR errors, check.

Usage (run with python3 -I):
  subs.py extract IN.(srt|ass|vtt) -o WORK.json [--drop-lyrics] [--lyrics-file F] [--dump DUMP.txt]
  subs.py build WORK.json TRANS.txt -o OUT.srt [--mode bilingual|mono] [--order trans-first|source-first]
  subs.py merge A.srt B.srt -o OUT.srt [--shift-b MS] [--min-overlap 0.3]
  subs.py clean IN.srt -o OUT.srt [--rules RULES.tsv] [--report]
  subs.py check OUT.srt [--source WORK.json]
  subs.py convert IN.ass -o OUT.srt
"""
import argparse, json, re, sys


def _read(path, mode='r'):
    with open(path, mode, **({} if 'b' in mode else {'encoding': 'utf-8'})) as f:
        return f.read()


def _write(path, text):
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def _jload(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)

CJK = re.compile(r'[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]')

# ---------- reading ----------
def read_text(path):
    raw = _read(path, 'rb')
    for enc in ('utf-8-sig', 'utf-16', 'gb18030', 'cp1252', 'latin-1'):
        try:
            t = raw.decode(enc)
            if enc == 'utf-16' and not raw[:2] in (b'\xff\xfe', b'\xfe\xff'):
                continue
            return t.replace('\r\n', '\n').replace('\r', '\n')
        except UnicodeDecodeError:
            continue
    raise SystemExit(f'cannot decode {path}')

def ts_to_ms(t):
    t = t.strip().replace('.', ',')
    h, m, rest = t.split(':')
    s, ms = (rest.split(',') + ['0'])[:2]
    return ((int(h) * 60 + int(m)) * 60 + int(s)) * 1000 + int(ms.ljust(3, '0')[:3])

def ms_to_ts(ms):
    ms = max(0, int(ms))
    h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f'{h:02d}:{m:02d}:{s:02d},{ms:03d}'

def parse_srt(text):
    cues = []
    for block in re.split(r'\n\s*\n', text.strip()):
        lines = block.split('\n')
        idx = next((i for i, l in enumerate(lines) if '-->' in l), None)
        if idx is None:
            continue
        a, b = lines[idx].split('-->')
        body = [re.sub(r'</?[ibu]>|\{\\[^}]*\}', '', l).rstrip() for l in lines[idx + 1:]]
        body = [l for l in body if l.strip()]
        if body:
            cues.append({'start': ts_to_ms(a), 'end': ts_to_ms(b.split()[0]), 'lines': body})
    return cues

def parse_vtt(text):
    text = re.sub(r'^WEBVTT.*?\n\n', '', text, flags=re.S)
    text = re.sub(r'(\d\d:\d\d)\.(\d\d\d)', r'\1,\2', text)
    text = re.sub(r'^(\d\d:\d\d,\d\d\d) -->', r'00:\1 -->', text, flags=re.M)
    text = re.sub(r'--> (\d\d:\d\d,\d\d\d)', r'--> 00:\1', text)
    return parse_srt(text)

def ass_time(t):
    h, m, s = t.split(':'); s, cs = s.split('.')
    return ((int(h) * 60 + int(m)) * 60 + int(s)) * 1000 + int(cs) * 10

def parse_ass(text, styles=None):
    """Keep dialogue; drop styles that look like karaoke/credits/OP/ED unless styles given."""
    cues, fmt = [], None
    for l in text.split('\n'):
        if l.startswith('Format:') and fmt is None and 'Text' in l and 'Start' in l:
            fmt = [x.strip() for x in l[7:].split(',')]
        if not l.startswith('Dialogue:'):
            continue
        f = fmt or ['Layer', 'Start', 'End', 'Style', 'Name', 'MarginL', 'MarginR', 'MarginV', 'Effect', 'Text']
        parts = l[9:].split(',', len(f) - 1)
        d = dict(zip(f, [p.strip() for p in parts]))
        st = d.get('Style', '')
        if styles is not None and st not in styles:
            continue
        if styles is None and re.search(r'karaoke|kara|credit|\bop\b|\bed\b|romaji|song|lyric', st, re.I):
            continue
        txt = re.sub(r'\{[^}]*\}', '', d.get('Text', '')).replace('\\h', ' ')
        lines = [x.strip() for x in re.split(r'\\[Nn]', txt) if x.strip()]
        if lines:
            cues.append({'start': ass_time(d['Start']), 'end': ass_time(d['End']), 'lines': lines, 'style': st})
    cues.sort(key=lambda c: (c['start'], c['end']))
    return cues

def load(path, styles=None):
    t = read_text(path)
    p = path.lower()
    if p.endswith(('.ass', '.ssa')):
        return parse_ass(t, styles)
    if p.endswith('.vtt'):
        return parse_vtt(t)
    return parse_srt(t)

def write_srt(cues, path):
    out = []
    for i, c in enumerate(cues, 1):
        out.append(f"{i}\n{ms_to_ts(c['start'])} --> {ms_to_ts(c['end'])}\n" + '\n'.join(c['lines']) + '\n')
    _write(path, '\n'.join(out))

# ---------- lyrics detection ----------
ROMAJI_WORDS = set('wo wa ga ni no de mo to yo ne sa ka kara made dake naku nai shite kimi boku ore watashi sekai kokoro yume sora hikari kono sono ano itsumo mada ima koko soko doko nagara kotoba hitotsu anata ai koi namida kaze hoshi tsuki asu ashita'.split())
EN_STOP = set('the an and of is are you he she it we they this that with for in on at was were my your me not do what will can'.split())

def looks_romaji(line):
    if "'" in line or not re.fullmatch(r"[A-Za-z ,.!?~\-]+", line.strip()):
        return False
    w = re.findall(r"[A-Za-z]+", line)
    if len(w) == 1:
        return len(w[0]) >= 6 and w[0].lower() not in EN_STOP and bool(re.search(r'([aeiou]|n)$', w[0].lower())) and len(re.findall(r'[aeiou]', w[0].lower())) >= 3
    if len(w) < 2:
        return False
    low = [x.lower() for x in w]
    if set(low) & EN_STOP:
        return False
    vowel_end = sum(1 for x in low if re.search(r'([aeiou]|n)$', x)) / len(low)
    particles = bool(set(low) & ROMAJI_WORDS)
    return vowel_end == 1.0 or (vowel_end >= 0.85 and particles) or (vowel_end >= 0.6 and particles and len(low) >= 3)

def lyric_mask(cues, extra=None):
    """A cue is a lyric if its last line is romaji (translation + romaji pair) or in the extra list.
    Then keep only lyric cues that sit in a run of >=3 (OP/ED blocks), to avoid false hits."""
    extra = extra or set()
    def is_lyric(c):
        last = c['lines'][-1].strip()
        if last in extra or ' '.join(c['lines']).strip() in extra:
            return True
        return len(c['lines']) >= 2 and bool(looks_romaji(last))
    raw = [is_lyric(c) for c in cues]
    # neighbour rule: short ASCII second line next to a lyric cue (e.g. 'Mosaic kakera')
    for i, c in enumerate(cues):
        if raw[i] or len(c['lines']) < 2:
            continue
        last = c['lines'][-1].strip()
        w = re.findall(r"[A-Za-z]+", last)
        near = any(raw[j] for j in range(max(0, i - 2), min(len(raw), i + 3)) if j != i)
        if near and w and len(w) <= 4 and "'" not in last and re.fullmatch(r"[A-Za-z ,.!?~\-]+", last) \
           and not set(x.lower() for x in w) & EN_STOP and not last[0].islower() \
           and sum(bool(re.search(r'([aeiou]|n)$', x.lower())) for x in w) / len(w) >= 0.5:
            first = c['lines'][0]
            if not re.fullmatch(r"[A-Za-z ,.!?~\-]+", first) or first.split()[0].lower() != w[0].lower():
                raw[i] = True
    mask = raw[:]
    for i, r in enumerate(raw):
        if r and cues[i]['lines'][-1].strip() not in extra:
            lo, hi = max(0, i - 3), min(len(raw), i + 4)
            if sum(raw[lo:hi]) < 3:
                mask[i] = False
    return mask

# ---------- commands ----------
def cmd_extract(a):
    styles = set(a.styles.split(',')) if a.styles else None
    cues = load(a.input, styles)
    dropped = []
    if a.drop_lyrics:
        extra = set()
        if a.lyrics_file:
            extra = set(l.strip() for l in _read(a.lyrics_file).split('\n') if l.strip())
        m = lyric_mask(cues, extra)
        dropped = [c for c, x in zip(cues, m) if x]
        cues = [c for c, x in zip(cues, m) if not x]
    if a.save_lyrics and dropped:
        old = set()
        try:
            old = set(l.strip() for l in _read(a.save_lyrics).split('\n') if l.strip())
        except FileNotFoundError:
            pass
        old |= set(c['lines'][-1].strip() for c in dropped)
        _write(a.save_lyrics, '\n'.join(sorted(old)) + '\n')
    _write(a.output, json.dumps({'source': a.input, 'cues': cues}, ensure_ascii=False))
    print(f'{len(cues)} cues kept, {len(dropped)} lyric cues dropped -> {a.output}')
    for c in dropped[:60]:
        print('  [lyric]', ms_to_ts(c['start']), ' | '.join(c['lines']))
    if a.dump:
        with open(a.dump, 'w', encoding='utf-8') as f:
            for i, c in enumerate(cues, 1):
                f.write(f"{i}\t{' '.join(c['lines'])}\n")
        print('dump ->', a.dump)

def read_translation(path, n):
    rows = _read(path).split('\n')
    rows = [r for r in rows if r.strip()]
    numbered = all(re.match(r'^\d+\t', r) for r in rows)
    if numbered:
        d = {}
        for r in rows:
            k, v = r.split('\t', 1)
            d[int(k)] = v
        missing = [i for i in range(1, n + 1) if i not in d]
        extra = [k for k in d if k < 1 or k > n]
        if missing or extra:
            raise SystemExit(f'numbering problem: missing {missing[:20]} extra {extra[:20]}')
        return [d[i] for i in range(1, n + 1)]
    if len(rows) != n:
        raise SystemExit(f'line count mismatch: translation has {len(rows)} lines, source has {n} cues')
    return rows

def cmd_build(a):
    src = _jload(a.work)['cues']
    tr = read_translation(a.translation, len(src))
    out = []
    for c, t in zip(src, tr):
        tl = [x.strip() for x in t.split('\\n') if x.strip()]
        if a.mode == 'mono':
            lines = tl
        elif a.order == 'source-first':
            lines = c['lines'] + tl
        else:
            lines = tl + c['lines']
        out.append({'start': c['start'], 'end': c['end'], 'lines': lines})
    write_srt(out, a.output)
    print(f'{len(out)} cues -> {a.output} ({a.mode})')

def cmd_merge(a):
    A = load(a.a); B = load(a.b)
    for c in B:
        c['start'] += a.shift_b; c['end'] += a.shift_b
    used = [False] * len(B)
    out = []
    j0 = 0
    for c in A:
        got = []
        while j0 < len(B) and B[j0]['end'] < c['start'] - 5000:
            j0 += 1
        j = j0
        while j < len(B) and B[j]['start'] < c['end']:
            ov = min(c['end'], B[j]['end']) - max(c['start'], B[j]['start'])
            dur = max(1, min(c['end'] - c['start'], B[j]['end'] - B[j]['start']))
            if ov / dur >= a.min_overlap:
                got.append(j)
            j += 1
        lines_b = []
        for k in got:
            if not used[k] or a.allow_repeat:
                lines_b += B[k]['lines']
            used[k] = True
        out.append({'start': c['start'], 'end': c['end'], 'lines': c['lines'] + lines_b})
    orphans = [] if a.drop_orphans else [B[k] for k in range(len(B)) if not used[k]]
    for c in orphans:
        out.append({'start': c['start'], 'end': c['end'], 'lines': c['lines']})
    out.sort(key=lambda c: c['start'])
    write_srt(out, a.output)
    matched = sum(used)
    print(f'A={len(A)} B={len(B)} matched B cues={matched} unmatched B cues={len(B) - matched}'
          f' ({"dropped" if a.drop_orphans else "kept as own cues"}) -> {a.output}')
    if len(B) and matched / len(B) < 0.8:
        print('WARNING: under 80% of B matched. Files may be out of sync; try --shift-b (ms).')
        print('Hint: first A cue', ms_to_ts(A[0]['start']), '| first B cue', ms_to_ts(B[0]['start'] - a.shift_b))

DEFAULT_RULES = [
    (r'^l(?=\.\.\.| )', 'I'),            # l... -> I...
    (r'(?<= )l(?=\.\.\.| )', 'I'),
    (r'\b([A-Z])\. ([A-Z])\b(?=[.?!, ]|$)', r'\1.\2'),   # C. C -> C.C
    (r' {2,}', ' '),
    (r'\s+([?!,])(?=\s|$)', r'\1'),
]
SUSPECT = [
    (r'(?<=\w)![A-Za-z]|! [a-z]{2,}\b', 'exclamation glued to a word (OCR: often a misread capital letter)'),
    (r'(^| )l( |\.|$)', "lone lowercase 'l' (usually 'I')"),
    (r'\b[A-Z]\. [A-Z]\b', 'spaced initials'),
    (r'\b[a-z]+[A-Z][a-z]+\b', 'mixed case inside word'),
    (r'\b(\w+) \1\b', 'doubled word'),
    (r'[|\\]', 'stray | or \\'),
]

def cmd_clean(a):
    rules = list(DEFAULT_RULES)
    if a.rules:
        for l in _read(a.rules).split('\n'):
            if l.strip() and not l.startswith('#') and '\t' in l:
                k, v = l.rstrip('\n').split('\t', 1)
                rules.insert(0, (k, v))
    for spec in a.bang or []:
        frag, word = spec.split('=', 1)
        f = re.escape(frag)
        rules.insert(0, (r'!\s?(?i:' + f + r')\b', word))
        rules.insert(0, (r'(?<=[\w,])!\s?(?i:' + f + r')\b', ' ' + word))
    cues = load(a.input)
    changes = 0
    for c in cues:
        new = []
        for l in c['lines']:
            if CJK.search(l):
                new.append(l); continue
            o = l
            for k, v in rules:
                l = re.sub(k, v, l)
            changes += o != l
            if o != l and a.verbose:
                print(f'  {o!r} -> {l!r}')
            new.append(l)
        c['lines'] = new
    if a.output:
        write_srt(cues, a.output)
        print(f'{changes} lines changed -> {a.output}')
    if a.report:
        hits = {}
        for c in cues:
            for l in c['lines']:
                if CJK.search(l):
                    continue
                for k, why in SUSPECT:
                    if re.search(k, l):
                        hits.setdefault(why, []).append(l)
        # OCR guess: a capital letter misread as '!' -> '! ero' / 'word! Ero' where 'Zero' exists in the file
        words = {}
        for c in cues:
            for l in c['lines']:
                for w in re.findall(r"[A-Za-z]+", re.sub(r"!\s?[A-Za-z]+", " ", l)):
                    words[w] = words.get(w, 0) + 1
        guess = {}
        for c in cues:
            for l in c['lines']:
                for m in re.finditer(r"!\s?([A-Za-z]{2,})\b", l):
                    frag = m.group(1)
                    if m.start() > 0 and l[m.start() - 1] in '!?' and frag[0].isupper():
                        continue
                    cands = [(words.get(L + frag.lower(), 0), L + frag.lower()) for L in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ']
                    n, best = max(cands)
                    if n >= 3 and words.get(frag, 0) + words.get(frag.lower(), 0) < 2:
                        guess.setdefault(m.group(0) + ' -> ' + best, 0)
                        guess[m.group(0) + ' -> ' + best] += 1
        if guess:
            print('== likely OCR letter->"!" errors (add rules to a .tsv, then re-run clean):')
            for k, v in sorted(guess.items(), key=lambda x: -x[1]):
                print(f'    {k}  ({v}x)')
            print("    fix with: --bang FRAG=WORD (e.g. --bang ero=Zero), it handles spacing for you")
        for why, ls in hits.items():
            print(f'== {why}: {len(ls)}')
            for l in ls[:25]:
                print('   ', l)

def cmd_check(a):
    cues = load(a.input)
    probs = []
    for i, c in enumerate(cues, 1):
        if c['end'] <= c['start']:
            probs.append((i, 'end <= start'))
        if i > 1 and c['start'] < cues[i - 2]['start']:
            probs.append((i, 'not sorted'))
        if not c['lines']:
            probs.append((i, 'empty'))
        if any('\\n' in l for l in c['lines']):
            probs.append((i, 'literal \\n'))
    print(f'{len(cues)} cues')
    if a.source:
        src = _jload(a.source)['cues']
        if len(src) != len(cues):
            probs.append((0, f'cue count {len(cues)} != source {len(src)}'))
        else:
            for i, (s, c) in enumerate(zip(src, cues), 1):
                if s['start'] != c['start']:
                    probs.append((i, 'timing differs from source')); break
    if a.target_script:
        rx = {'cjk': r'[\u4e00-\u9fff]', 'kana': r'[\u3040-\u30ff]', 'hangul': r'[\uac00-\ud7af]',
              'cyrillic': r'[\u0400-\u04ff]', 'arabic': r'[\u0600-\u06ff]'}[a.target_script]
        miss = [i for i, c in enumerate(cues, 1) if not any(re.search(rx, l) for l in c['lines'])]
        print(f'{len(miss)} cues without {a.target_script} text (names/interjections are normal):', miss[:30])
    for p in probs[:50]:
        print('  cue', p[0], ':', p[1])
    print('OK' if not probs else f'{len(probs)} problem(s)')

def cmd_convert(a):
    styles = set(a.styles.split(',')) if a.styles else None
    write_srt(load(a.input, styles), a.output)
    print('->', a.output)

def main():
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest='cmd', required=True)
    e = s.add_parser('extract'); e.add_argument('input'); e.add_argument('-o', '--output', required=True)
    e.add_argument('--drop-lyrics', action='store_true'); e.add_argument('--lyrics-file'); e.add_argument('--save-lyrics'); e.add_argument('--dump'); e.add_argument('--styles')
    b = s.add_parser('build'); b.add_argument('work'); b.add_argument('translation'); b.add_argument('-o', '--output', required=True)
    b.add_argument('--mode', choices=['bilingual', 'mono'], default='bilingual')
    b.add_argument('--order', choices=['trans-first', 'source-first'], default='trans-first')
    m = s.add_parser('merge'); m.add_argument('a'); m.add_argument('b'); m.add_argument('-o', '--output', required=True)
    m.add_argument('--shift-b', type=int, default=0); m.add_argument('--min-overlap', type=float, default=0.3)
    m.add_argument('--allow-repeat', action='store_true'); m.add_argument('--drop-orphans', action='store_true')
    c = s.add_parser('clean'); c.add_argument('input'); c.add_argument('-o', '--output')
    c.add_argument('--rules'); c.add_argument('--bang', action='append', help="OCR fix: --bang ero=Zero turns '! ero'/'word! Ero' into 'Zero'"); c.add_argument('--report', action='store_true'); c.add_argument('--verbose', action='store_true')
    k = s.add_parser('check'); k.add_argument('input'); k.add_argument('--source')
    k.add_argument('--target-script', choices=['cjk', 'kana', 'hangul', 'cyrillic', 'arabic'])
    v = s.add_parser('convert'); v.add_argument('input'); v.add_argument('-o', '--output', required=True); v.add_argument('--styles')
    a = p.parse_args()
    {'extract': cmd_extract, 'build': cmd_build, 'merge': cmd_merge, 'clean': cmd_clean,
     'check': cmd_check, 'convert': cmd_convert}[a.cmd](a)

if __name__ == '__main__':
    main()
