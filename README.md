# Subtitle Studio

**A Claude skill for anime and TV subtitles you download, not the ones you make.**

Fan-sourced and DVD-rip subtitles (SubDL, OpenSubtitles, old rips) are messy: OCR turns `Zero` into `! ero`, opening and ending songs are mixed in with dialogue as romaji, and names drift from one episode to the next. Subtitle Studio lets Claude fix all of that and give you a whole season in one or two languages on screen at once.

| You have | You get |
|---|---|
| A season of English `.srt` with OCR errors | Clean English subs |
| One subtitle file per episode | The same episodes **translated**, alone or **bilingual** (e.g. Chinese on top, English below) |
| Two files in two languages | One **merged** bilingual file, aligned by timing |

## What makes it different

- **OCR repair for DVD rips.** It learns from the file itself: if `Zero` appears 40 times, `! ero` and `himself! Ero` are flagged and fixed (`--bang ero=Zero`), along with `l...` → `I...` and `C. C` → `C.C`.
- **OP/ED lyrics removal.** Detects translation + romaji song cues, remembers them across episodes, and never translates song lyrics.
- **Season-scale consistency.** A shared glossary keeps every name spelled the same from episode 1 to 25.
- **Strict alignment.** Every translated line is numbered; the build refuses a single missing or extra line, so subtitles never slide out of sync.
- **SRT, ASS and VTT in, clean UTF-8 SRT out.** No dependencies, Python 3 only.

## Example

Input (`examples/episode_ocr.srt`, an invented episode):

```
! aito, wait! Where are you going?!
l... I just need some air.
Ask R. K about it.
The stars I gathered in my hands / Hoshi no kakera wo atsumete   ← opening song
```

```bash
python3 -I scripts/subs.py clean episode_ocr.srt --report
#   ! aito -> Kaito  (2x)
python3 -I scripts/subs.py clean episode_ocr.srt -o clean.srt --bang aito=Kaito
python3 -I scripts/subs.py extract clean.srt -o work.json --drop-lyrics
#   10 cues kept, 4 lyric cues dropped
```

Output after Claude translates (bilingual mode):

```
凯斗，等等！你要去哪里？！
Kaito, wait! Where are you going?!

我……我只是需要透透气。
I... I just need some air.
```

## Install

**Claude Code**

```
/plugin marketplace add Klaiveft/subtitle-studio
/plugin install subtitle-studio@klaiveft-subtitle-studio
```

**Claude (web or desktop app):** Plugins › Add › *Add marketplace* and paste `https://github.com/Klaiveft/subtitle-studio`.
Or download `subtitle-studio.skill` from the Releases page and use Plugins › Add › *Upload plugin*.

## Use

Send Claude your subtitle files (or a zip of the season) and ask in plain words:

- "Fix the OCR mistakes in these English subtitles."
- "Translate episodes 1–12 into Chinese, Chinese on top and English below."
- "Merge these French and English subtitles into one file."

Claude runs the script for the mechanical parts (parsing, cleaning, lyrics, alignment, checks) and does the translation itself.

## The script on its own

`plugins/subtitle-studio/skills/subtitle-studio/scripts/subs.py` also works without Claude:

| Command | Does |
|---|---|
| `extract` | Parse a file, drop song lyrics, dump numbered lines to translate |
| `build` | Rebuild a mono or bilingual `.srt` from a numbered translation |
| `merge` | Combine two files in two languages by timing (`--shift-b` for offset) |
| `clean` | Fix and report OCR errors (`--report`, `--bang`, `--rules`) |
| `check` | Verify cue count, timing and target-language coverage |
| `convert` | ASS/VTT → SRT |

Run the tests: `python3 -m unittest discover -s tests`

## Limits

- Translation quality is Claude's: have a native speaker skim one episode if you can't read the target language.
- Lyrics detection targets Japanese romaji song lines; songs in other languages need a lyrics list (`--lyrics-file`).
- No subtitle files from real shows are included in this repository.

## License

MIT

---

🇫🇷 **En bref :** skill Claude pour les sous-titres d'anime et de séries téléchargés (rips DVD) : correction des erreurs d'OCR, retrait des paroles de génériques, traduction en une ou deux langues à l'écran, fusion de deux fichiers, cohérence des noms sur toute une saison.
