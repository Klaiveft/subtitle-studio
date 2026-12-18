---
name: subtitle-studio
description: Fix, translate and combine downloaded subtitles for anime and TV series (SRT/ASS/VTT), especially DVD-rip subtitles with OCR errors and OP/ED song lyrics. Use when the user brings subtitle files or a zip of a season and wants them translated, made bilingual (two languages on screen at once), merged from two files, or cleaned of OCR mistakes.
---

# Subtitle Studio

Built for fan-sourced subtitles (SubDL, OpenSubtitles, DVD rips) of anime and series: they often contain OCR mistakes, karaoke/romaji song lines, and need to stay consistent across a whole season. One dependency-free script does the mechanical work: `scripts/subs.py` (Python 3). Always run it with `python3 -I`.

| The user wants | Feature |
|---|---|
| "Translate these subtitles into X" | **Translate → mono** |
| "I want X and Y on screen at the same time" from one source file | **Translate → bilingual** (translation + original in each cue) |
| "I have two files, one per language, put them together" | **Merge** (aligns by timing, no translation) |
| "There are weird typos like `! ero` in the subs" | **Clean** OCR errors |

If unclear, ask once: target language, mono or bilingual, which language on top (default: translation on top, original below). If the user has an earlier episode in the format they like, open it and reproduce it exactly (language order, lyrics kept or dropped, file naming).

Reply in the user's language.

## Setup

1. Copy the files to a work folder; unzip archives into their own folder.
2. List episodes and formats. The script reads `.srt`, `.ass`, `.vtt` and always writes UTF-8 `.srt`.
3. **Before translating**, create `glossary.md` in the work folder: characters, places, organisations, mechs/items, recurring terms, with the chosen target-language form (e.g. `Lelouch → 鲁路修`, `Zero → Zero`). Use official or the most common fan forms in the target language; when unsure keep the original Latin spelling. The glossary is authoritative for the whole series.

## 1. Clean OCR errors (do this first on downloaded subs)

DVD-rip subtitles are OCR'd from images: a capital read as `!` (`! ero` for `Zero`), `l` for `I`, spaced initials (`C. C`), glued words.

```bash
S=<skill dir>/scripts/subs.py
python3 -I $S clean EP04.srt --report                         # diagnose only
python3 -I $S clean EP04.srt -o EP04.clean.srt --bang ero=Zero --rules rules.tsv --verbose
```

- `--report` lists suspects and guesses eaten capitals from the rest of the file: `! ero -> Zero (4x)`.
- `--bang FRAG=WORD` fixes that pattern and handles spacing (`himself! Ero` → `himself Zero`).
- `rules.tsv`: one `regex<TAB>replacement` per line for misspelled names (`Viletta\tVilletta`).
- Built-in rules always apply (`l...` → `I...`, `C. C` → `C.C`, double spaces). Lines in CJK scripts are never touched.
- Re-run `--report` on the result; only obvious false positives may remain.

## 2. Translate (mono or bilingual)

```bash
python3 -I $S extract EP03.clean.srt -o w03.json --drop-lyrics --save-lyrics lyrics.txt --dump d03.txt
```

- `--drop-lyrics` removes OP/ED song cues (translation + romaji pairs). The script prints what it drops: **check the list**. `--save-lyrics` stores the lyric lines; on later episodes add `--lyrics-file lyrics.txt` so they are always caught. Run it first on 2–3 episodes (including one from the second half, openings often change) to fill `lyrics.txt`.
- Never translate song lyrics (copyright): drop them, or keep the original line untranslated if the user wants them.
- `.ass`: karaoke/credit styles are skipped automatically; `--styles Default,Titles` to choose.

Read `d03.txt` (`number<TAB>text`, one line per cue) and write the translation to `t03.txt`:

- **One line per cue, same number prefix**: `12\tWhy did you let them escape?!`
- Line break inside a cue: literal `\n` (episode title + line, or two speakers).
- Natural spoken register, not word-for-word. A sentence split over two cues stays split at the same point.
- Translate signs, episode titles and on-screen text too.
- Translate through OCR errors in the source (`! ero` means "Zero"): the translation must carry the right name.
- Follow `glossary.md`; add new names as they appear.
- Write the whole episode with the Write tool (no shell heredoc for non-Latin text).

```bash
python3 -I $S build w03.json t03.txt -o "Series_S01E03_-_ZH_EN.srt" --mode bilingual   # or --mode mono
python3 -I $S check "Series_S01E03_-_ZH_EN.srt" --source w03.json --target-script cjk
```

- `build` refuses missing or extra numbers: fix `t03.txt`, never force it.
- `--order source-first` puts the original on top.
- `--target-script` (`cjk`, `kana`, `hangul`, `cyrillic`, `arabic`) lists cues with no target-language text; only bare names or interjections are acceptable.

## 3. Merge two existing files

```bash
python3 -I $S merge EP03.fr.srt EP03.en.srt -o "Series_S01E03_-_FR_EN.srt"
```

- File A gives the timing and is shown on top; each cue of B attaches to the A cue it overlaps most.
- The script reports how many B cues found a match. Under 80 %, the files are offset: compare the first timings it prints and re-run with `--shift-b <ms>` (positive delays B).
- Unmatched B cues (often song lines) are kept as separate cues; `--drop-orphans` removes them.
- Clean both files first if they come from OCR.

## Verify before delivering (mandatory)

1. `check` passes for every file (same cue count and timings as the source).
2. Name consistency: search all outputs for each glossary entry and its plausible variants; exactly one form must appear.
3. No OCR leftovers in the source language (`clean --report` on the final file).
4. Read ~30 random source/translation pairs across the season (start, middle, end of episodes) for meaning and alignment.
5. Tell the user honestly what was checked automatically and what was not; if they don't read the target language, suggest a native reviewer for one episode.

## Delivery

- File names: `Series_S01E03_-_ZH_EN.srt` (top language, then bottom), letters, digits, `_`, `-`, `.` only.
- Full season: work episode by episode, send batches of 4–5 as they are ready, then one final zip.
- Final reply: what was produced, choices made (lyrics dropped, language order, OCR fixes), what remains unchecked.
