"""Run manually from backend/: python -m scripts.extract_rules"""
import json

from app.database import SessionLocal
from app.services.rule_learning import RuleThresholds, extract_rule_candidates


def main() -> None:
    db = SessionLocal()
    try:
        result = extract_rule_candidates(db, RuleThresholds.from_environment())
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    finally:
        db.close()


if __name__ == "__main__":
    main()
