# Vocabulary migration evaluation comparison

The original saved evaluation used Qwen2.5 3B Q4 on the 20-case French-heavy
dataset. Two runs after the centralized loader integration used the same model
and dataset. The text generation temperature is 0.3, so these runs are not
deterministic or seed-paired.

| Run | Cases | Extraction field accuracy | Missing-field accuracy | Offers with unsupported numbers | Mean time |
|---|---:|---:|---:|---:|---:|
| Saved legacy result (`results.json`, 13:34 UTC) | 20 | 92% | 90% | 7 | 3.92 s |
| New loader run (`vocabulary_new_results.json`, 18:45 UTC) | 20 | 92% | 90% | 10 | 3.79 s |
| New loader repeat (`vocabulary_repeat_results.json`, 18:52 UTC) | 20 | 92% | 90% | 6 | 3.67 s |

Both new runs retained 100% recall on the three expected misleading cases and
had no failed cases. The unsupported-number metric varied from 6 to 10 across
the two new runs, compared with 7 in the saved legacy run. That is a signal to
keep monitoring, but these runs do not establish a vocabulary-caused
regression because generated text is sampled and the legacy result was not
produced in a paired run.

Five added multilingual cases cover Arabic, Tunisian Derja in Arabic script,
Latin transliteration, and mixed French/Arabic/Derja. They achieved 5/5
expected field matches and 5/5 missing-field matches. One case
(`vocab-ar-grocery-03`) produced unsupported numbers `2` and `3` in generated
text. See `vocabulary_multilingual_results.json` for per-case details.

Legacy glossary files remain in place. This report is a pre-retirement
comparison; it does not authorize deleting or discarding any source entries.
