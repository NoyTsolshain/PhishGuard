#!/usr/bin/env python
# בדיקה שאין group-id חופפים בין train ל-valid

from prep_dataset import build_dataset


def main(root="data"):
    ds = build_dataset(root)          # בונה רק בזיכרון – לא שומר קבצים

    train_gids = set(ds["train"]["group_id"])
    valid_gids = set(ds["valid"]["group_id"])
    overlap    = train_gids & valid_gids

    print(f"מס’ group-id ב-train : {len(train_gids)}")
    print(f"מס’ group-id ב-valid : {len(valid_gids)}")
    print(f"חפיפה               : {len(overlap)}")
    if overlap:
        print("⚠️  קיימים group-id חופפים! למשל:", sorted(list(overlap))[:20])
    else:
        print("✓ אין חפיפה – הכול בסדר")


if __name__ == "__main__":
    main()
