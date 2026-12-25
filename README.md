# Gas / Split

Tracks shared fuel, tolls, food and payments, and shows who owes whom.

- **Google Sheet:** the [407 Sheet](https://docs.google.com/spreadsheets/d/1sXEm_B6vRTfb1-TdgJNWcDKyUYDfftK_bTD_5PJHnYI/preview) holds everything and does all the maths.
- **Website:** <https://uday220.github.io/gas-split-readonly/> shows the same numbers, read-only.
- **Desktop app:** double-click `Launch Gas Tracker.bat`. It needs only Python 3.10 or later.

The website and app read the Sheet every minute, so there is nothing to publish.

## Add something

1. In the Sheet's **Home** tab, click **+ Trip**, **+ Expense** or **+ Payment**. The app has the same buttons.
2. Fill in the next empty row.

If the **Check** column turns yellow, it says what is missing. A trip without a gas price is left out of the balances until you add one. People and each driver's usual fuel use are in the **Settings** tab, which holds up to five people.

## Oil surcharge

Trips from January 1, 2027 include an oil charge: distance x (oil change price / km between changes) for that driver's car. It is split like the gas. The rates are in the Sheet's **Settings** tab. To change one, add a new row with a new start date, so earlier trips keep their old rate. Do not also enter the oil change itself as an expense.

## Good to know

- The website and app can only read the Sheet live while its sharing is **Anyone with the link: Viewer**. Otherwise they show the saved copy in `docs/data.csv`, labelled with its date.
- That setting makes names, costs and notes visible to anyone with the link. Only people given edit access can change them.
- To undo a mistake, use **File > Version history** in the Sheet.
- Helper tabs (`Calc`, `Feed` and the old tracking) and helper columns are hidden. Do not rename or delete them.
- `gas_tracker.db` and `backups/` on the original computer are the ledger from before the move. They are not in this repository.
