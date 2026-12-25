# Catch up with the shared Gas / Split ledger

For a Claude Code session on another person's computer, to be followed when that person asks for it. They tracked trips, expenses or payments in their own copy of this project, and some of those entries never reached the shared ledger.

**Goal:** every real entry they have is in the shared Google Sheet exactly once, and their computer runs the current version.

## What changed

- The ledger is now the [407 Google Sheet](https://docs.google.com/spreadsheets/d/1sXEm_B6vRTfb1-TdgJNWcDKyUYDfftK_bTD_5PJHnYI/edit). It does all the maths.
- Supabase is paused and no longer used. The old `gas_tracker.py` and its local database are retired.
- The website and the new `gas_app.py` only read the Sheet. Nothing needs publishing.

## Rules

- Treat their database, backups and exports as read-only. Do not delete any of them.
- Never edit, overwrite or delete a row that is already in the Sheet. Only add rows.
- Show the person what you plan to add and get a clear yes before writing to the Sheet.
- If you are unsure whether an entry is a duplicate, ask. Do not guess or fill in missing details.
- Do not run the old app or push from the old code: it would replace the new website.
- Do not commit `catch-up.csv`, databases or backups. The repository is public.

## 1. Protect what they have

Ask the person to close the old app. Then copy their whole project folder to a new folder beside it, such as `Gas-backup-before-catch-up`, and check that the copy contains the data files.

## 2. Find their entries

Look in the project folder and ask the person where else they kept entries. Likely places:

- `gas_tracker.db`, the local database
- `backups/`, which holds `.db` files and `*_ledger.csv` exports. Exports made while using Supabase may be the only copy of those entries.
- Anything their own Claude Code sessions made, such as notes, spreadsheets or JSON files

## 3. Compare with the Sheet

Save this script outside the project folder as `catch_up.py`. It only reads the files you give it and writes `catch-up.csv` in the current folder.

```python
import csv, io, json, re, sqlite3, sys
from collections import Counter
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from urllib.request import urlopen

LIVE = "https://docs.google.com/spreadsheets/d/1sXEm_B6vRTfb1-TdgJNWcDKyUYDfftK_bTD_5PJHnYI/gviz/tq?tqx=out:csv&headers=0&sheet=Feed"
SAVED = "https://raw.githubusercontent.com/uday220/gas-split-readonly/master/docs/data.csv"
FIELDS = ["status", "tab", "date", "paid_by", "km", "gas_price", "fuel_use", "category", "description", "amount", "who", "paid_to", "notes", "reason", "source"]


def cents(value):
    return str(Decimal(str(value)).quantize(Decimal("0.01"), ROUND_HALF_UP))


def entry(tab, day, paid_by, **more):
    row = dict.fromkeys(FIELDS, "")
    row.update(tab=tab, date=day, paid_by=paid_by, **more)
    return row


def names(people):
    return ", ".join(people)


def from_db(path):
    db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    drivers = json.loads((db.execute("SELECT value FROM settings WHERE key = 'drivers'").fetchone() or ["{}"])[0])
    for r in map(dict, db.execute("SELECT * FROM trips ORDER BY event_date, id")):
        rate = r.get("fuel_efficiency") or drivers.get(r["driver"])
        price = r["price_cents"]
        amount = "" if price is None or not rate else cents(r["kms"] * rate * price / 10000)
        yield entry("Trips", r["event_date"], r["driver"], km=f"{r['kms']:g}", gas_price="" if price is None else f"{price:g}",
                    fuel_use=rate or "", amount=amount, who=names(json.loads(r["attendees"])), notes=r["notes"])
    for r in db.execute("SELECT * FROM expenses ORDER BY event_date, id"):
        yield entry("Expenses", r["event_date"], r["payer"], category=r["category"], description=r["description"],
                    amount=cents(r["amount"]), who=names(json.loads(r["attendees"])), notes=r["notes"])
    for r in db.execute("SELECT * FROM payments ORDER BY event_date, id"):
        yield entry("Payments", r["event_date"], r["payer"], paid_to=r["payee"], amount=cents(r["amount"]), notes=r["notes"])
    db.close()


def from_ledger_csv(path):
    """Old app exports hold one line per person; an entry ends at its 'Paid upfront' or 'Received from' line."""
    who = []
    for r in csv.DictReader(io.StringIO(path.read_text(encoding="utf-8-sig"))):
        reason = r["Reason"] or ""
        if reason == "Share of cost":
            who.append(r["Person"])
        elif reason == "Paid upfront":
            common = dict(amount=cents(r["Total event cost"]), who=names(who), notes=r["Notes"])
            if r["Type"] == "Trip":
                km = re.match(r"([\d.e+]+) km", r["Description"]).group(1)
                yield entry("Trips", r["Date"], r["Paid by"], km=f"{float(km):g}", reason="Export has no gas price or fuel use. Ask for them.", **common)
            else:
                category, _, text = r["Description"].partition(": ")
                yield entry("Expenses", r["Date"], r["Paid by"], category=category, description=text, **common)
            who = []
        elif reason.startswith("Received from"):
            yield entry("Payments", r["Date"], r["Paid by"], paid_to=r["Person"], amount=cents(r["Total event cost"]), notes=r["Notes"])


def from_sheet(text):
    for r in csv.reader(io.StringIO(text)):
        if r and r[0] == "trip":
            yield entry("Trips", r[1], r[3], km=f"{float(r[2].split(' km')[0] or 0):g}", amount=r[4], who=r[5])
        elif r and r[0] == "expense":
            yield entry("Expenses", r[1], r[3], description=r[2], amount=r[4], who=r[5])
        elif r and r[0] == "payment":
            yield entry("Payments", r[1], r[3], amount=r[4], paid_to=r[5])


def key(e):
    who = frozenset(n.strip() for n in e["who"].split(",") if n.strip())
    return e["tab"], e["date"], e["paid_by"], e["km"], e["amount"], who, e["paid_to"]


def looks_related(a, b):
    if a["tab"] != b["tab"]:
        return False
    gap = abs((date.fromisoformat(a["date"]) - date.fromisoformat(b["date"])).days)
    same_payer, same_amount = a["paid_by"] == b["paid_by"], a["amount"] == b["amount"]
    if gap == 0:
        return a["tab"] == "Trips" or same_payer or same_amount
    return gap <= 3 and same_payer and same_amount


def load_sheet(saved_feed):
    if saved_feed:
        return Path(saved_feed).read_text(encoding="utf-8-sig"), "the Feed file you saved"
    for url, name in ((LIVE, "the live Sheet"), (SAVED, "the SAVED COPY on GitHub, which may be missing newer entries")):
        try:
            text = urlopen(url, timeout=30).read().decode("utf-8")
            if text.lstrip('"').startswith(("person", "saved")):
                return text, name
        except OSError:
            pass
    sys.exit("Could not read the Sheet or the saved copy.")


def main():
    args = sys.argv[1:]
    feed = args.pop(args.index("--feed") + 1) if "--feed" in args else None
    args = [a for a in args if a != "--feed"]
    if not args:
        sys.exit("Usage: python catch_up.py [--feed feed.csv] FILE.db FILE_ledger.csv ...")
    text, source = load_sheet(feed)
    ours = list(from_sheet(text))

    theirs, seen = [], Counter()
    for path in sorted(map(Path, args), key=lambda p: p.suffix != ".db"):  # Databases first: they have more detail.
        found = Counter()
        for e in from_db(path) if path.suffix == ".db" else from_ledger_csv(path):
            found[key(e)] += 1
            if found[key(e)] > seen[key(e)]:  # The same entry in several backups counts once.
                seen[key(e)] += 1
                theirs.append({**e, "source": path.name})

    left = Counter(map(key, ours))
    missing = []
    for e in theirs:
        if left[key(e)]:
            left[key(e)] -= 1
        else:
            missing.append(e)
    unmatched = [e for e in ours if left[key(e)] > 0]
    for e in missing:
        match = next((o for o in unmatched + ours if looks_related(e, o)), None)
        e["status"] = "CHECK" if match else "NEW"
        if match:
            told = ", ".join(v for v in (match["date"], match["paid_by"], match["km"] and match["km"] + " km", match["description"], "$" + (match["amount"] or "no price"), match["who"], match["paid_to"]) if v)
            e["reason"] = " ".join(filter(None, [f"The Sheet has a similar entry: {told}.", e["reason"]]))
    missing.sort(key=lambda e: (e["status"] != "NEW", e["date"], e["tab"]))
    with open("catch-up.csv", "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, FIELDS)
        writer.writeheader()
        writer.writerows(missing)

    print(f"Compared with {source}: {len(ours)} entries.")
    print(f"Theirs: {len(theirs)} entries. Already in the Sheet: {len(theirs) - len(missing)}.")
    for e in missing:
        print(f"{e['status']:5} {e['tab']:8} {e['date']} {e['paid_by']} {e['km'] and e['km'] + ' km '}{e['description']} ${e['amount'] or '(no price)'} [{e['who'] or 'to ' + e['paid_to']}] {e['reason']}")
    print(f"In the Sheet with no exact match in their files: {len(unmatched)}.")
    print("Saved catch-up.csv. Nothing else was changed.")


if __name__ == "__main__":
    main()
```

Run it on the newest database and newest ledger export. Older backups can be added too: repeated entries are counted once. But an older backup can also bring back entries that were later corrected or deleted, so question anything that only an old file has.

```
python catch_up.py path/to/gas_tracker.db path/to/newest_ledger.csv
```

**Check the first line it prints.** If it says SAVED COPY and you have a Google Sheets connector, read `Feed!A:H` from the Sheet, save it as `feed.csv` with the same columns and no header, and run again with `--feed feed.csv`. If you cannot read the Sheet, continue, but tell the person that newer Sheet entries were not checked.

Add entries from any other notes to the list by hand, with the same columns. Check them against the Sheet yourself.

## 4. Agree on the list with the person

- **NEW:** nothing similar is in the Sheet. Confirm that it really happened and was not deleted on purpose.
- **CHECK:** the Sheet has something close. Show both versions. It may be the same entry with a different price, distance or date, or a separate entry on the same day. Add it only if it is separate. If it is the same entry and the details disagree, leave the Sheet alone and list the difference for Uday.
- **Oil surcharge:** from January 1, 2027 the Sheet adds an oil charge to each trip, so the same trip can show as CHECK with a slightly higher cost there. If everything else matches, it is already in the Sheet. Do not add the charge yourself or enter it as an expense.
- **Missing details:** ask for the gas price and fuel use where `reason` says so. If the price is unknown, leave it blank; the trip stays out of the balances until someone fills it in.
- **Names** must match the Sheet's **Settings** tab exactly. Ask about any other name.

## 5. Add the agreed entries

**If you have a Google Sheets connector and their Google account can edit the Sheet,** add the rows yourself:

1. Note the balances in `Home!B8:D12`.
2. Read each tab again right before writing. Someone may have just added the same entry.
3. Find the first empty row under the last date in column B. Write one block of values there, using the exact range. Do not use an "append" tool, because formula columns can confuse it.
4. Write only these columns. Column A and everything to the right of them are hidden or calculated, and typing there breaks the formulas.

| Tab | Columns | Values, in order |
|---|---|---|
| Trips | B to H | date, driver, distance in km, gas price in cents per litre, fuel use in L/100 km, who went, notes |
| Expenses | B to H | date, category (Toll, Food, Parking or Other), description, amount, paid by, shared with, notes |
| Payments | B to F | date, paid by, paid to, amount, notes |

Write dates as `2026-07-14`, numbers without `$`, and people as `Uday, Gurpreet`. "Who went" includes the driver. Put `'` in front of any text that starts with `=`, `+`, `-` or `@`.

**Otherwise,** do not ask for passwords or keys. Put only the agreed entries in `catch-up.csv` and have the person send it privately to Uday, who will have them added.

## 6. Check the result

After writing to the Sheet:

- The **Check** column says `OK` for each new row, or `Price pending` where that was agreed.
- `Home!B3` says `Everything adds up`, unless a gas price is still pending.
- The balances moved by the amounts you expect from the new entries.
- Running the comparison again shows no agreed entry as NEW.

If something is wrong, fix only the rows you just added.

## 7. Move their computer to the current version

Do this only after step 1 is done. Their `.db` files and backups are ignored by Git and stay where they are.

1. Run `git status`. Save any code changes of theirs: `git switch -c before-google-sheet`, then commit them there. Do not push that branch.
2. Run `git fetch origin`, `git switch master` and `git merge --ff-only origin/master`.
3. If the merge is refused, their `master` has its own commits. Those are kept on `before-google-sheet`. Ask the person before running `git reset --hard origin/master`.
4. Start `Launch Gas Tracker.bat` and check that it shows the same balances as the Sheet's **Home** tab. If it says "Saved copy", the Sheet is not shared for viewing yet; only Uday can change that.

If the folder is not a Git clone, clone `https://github.com/uday220/gas-split-readonly` into a new folder instead.

From now on, everyone adds entries in the Google Sheet and nowhere else.

## 8. Report back

Tell the person, in a form they can forward to Uday:

- how many entries were added, with date, who paid and amount for each
- entries where their version and the Sheet disagree, showing both
- anything skipped or still missing details
- the balances before and after
