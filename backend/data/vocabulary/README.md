# Dellel vocabulary data

`common.json`, one file from `categories/`, and `promotions.json` are the only
vocabulary files selected by `VocabularyLoader` for a generation request. The
loader matches aliases against the original input and extracted offer, prefers
longer expressions, reports translation conflicts, and sends only matched,
non-conflicting entries to Ollama.

`schema.json` defines the file format. `taxonomy.json` maps the existing French
category labels, plus Shoes and Pharmacy, to category slugs. Each entry has a
stable ID, typed aliases with script/language hints, Derja in Arabic and Latin
fields, Arabic/French/English values, scope, context, notes, review state, and
source provenance.

The migration is intentionally non-destructive. The old JSON files remain in
place. `migration_report.json` maps every legacy entry index to a destination
or records that the specialized date/taxonomy source remains in place.
`conflict_report.json` records normalized alias collisions and translation
signatures; do not resolve those by deleting entries or choosing a winner
without reviewing their meaning and context.

`legacy_unreviewed` and `needs_review` entries are not canonical translations.
They are passed as explicitly tentative context when relevant, and the loader
does not apply them as automatic string replacements. Only `approved` entries
may be treated as reviewed vocabulary. Approved merchant corrections continue
to be stored in the feedback database and exported separately; they do not
automatically alter these JSON files.

To regenerate migrated vocabulary and reports after editing the migration
mapping, run `python backend/scripts/migrate_vocabulary.py` from the project
root. The script reads the legacy inputs and rewrites only `backend/data/vocabulary/`.
